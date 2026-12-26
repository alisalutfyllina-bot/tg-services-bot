/*
 * Мини-приложение «Каталог услуг».
 * Экраны: «Кто вы?» → каталог (с выбором услуг) → заявка.
 * Заявка уходит боту через Telegram.WebApp.sendData() — сервер для приложения не нужен,
 * поэтому его можно бесплатно разместить на GitHub Pages.
 */
(() => {
  "use strict";

  // ---------------------------------------------------------------- Telegram
  const tg = window.Telegram && window.Telegram.WebApp;
  // Внутри Telegram platform = ios / android / tdesktop / macos / web..., в обычном браузере — "unknown".
  // initData для проверки не подходит: при запуске с кнопки клавиатуры Telegram его не передаёт.
  const inTelegram = Boolean(tg && tg.platform && tg.platform !== "unknown");
  const MAX_BYTES = 4096; // лимит Telegram на данные sendData

  const supports = (v) => Boolean(tg && tg.isVersionAtLeast && tg.isVersionAtLeast(v));

  if (tg) {
    tg.ready();
    tg.expand();
    if (supports("6.1")) {
      try { tg.setHeaderColor("secondary_bg_color"); } catch (_) {}
      try { tg.setBackgroundColor("secondary_bg_color"); } catch (_) {}
    }
    // чтобы прокрутка списка не сворачивала приложение свайпом вниз
    if (supports("7.7") && tg.disableVerticalSwipes) tg.disableVerticalSwipes();
  }

  const haptic = {
    tap() { if (supports("6.1")) tg.HapticFeedback.selectionChanged(); },
    ok() { if (supports("6.1")) tg.HapticFeedback.notificationOccurred("success"); },
    error() { if (supports("6.1")) tg.HapticFeedback.notificationOccurred("error"); },
  };

  function popup(text) {
    if (supports("6.2")) tg.showAlert(text);
    else window.alert(text);
  }

  // ---------------------------------------------------------------- Состояние
  const state = {
    data: null,
    screen: "home",
    segment: null,        // id сегмента («Кто вы»)
    filterBySegment: true,
    tab: "all",
    selected: new Set(),  // id выбранных услуг
  };

  const $ = (sel) => document.querySelector(sel);

  /** Создаёт DOM-элемент. Текст вставляется через textContent — без риска XSS. */
  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children) if (c) node.append(c);
    return node;
  }

  const segmentById = (id) => state.data.segments.find((s) => s.id === id);
  const serviceById = (id) => state.data.services.find((s) => s.id === id);
  const categoryById = (id) => state.data.categories.find((c) => c.id === id);

  // ---------------------------------------------------------------- Главная кнопка
  // В Telegram — нативная MainButton внизу экрана, в браузере — своя запасная кнопка.
  const main = {
    handler: null,
    set(text, handler) {
      this.handler = handler;
      if (inTelegram) {
        tg.MainButton.setParams({ text, is_visible: true, is_active: true });
      } else {
        $("#fallback-main").textContent = text;
        $("#fallback-bar").hidden = false;
        document.body.classList.add("has-fallback");
      }
    },
    hide() {
      this.handler = null;
      if (inTelegram) tg.MainButton.hide();
      else {
        $("#fallback-bar").hidden = true;
        document.body.classList.remove("has-fallback");
      }
    },
  };
  if (inTelegram) tg.MainButton.onClick(() => main.handler && main.handler());
  $("#fallback-main").addEventListener("click", () => main.handler && main.handler());

  // ---------------------------------------------------------------- Навигация
  const BACK = { catalog: "home", form: "catalog" };

  function go(screen, { push = true } = {}) {
    state.screen = screen;
    for (const s of ["home", "catalog", "form"]) $(`#screen-${s}`).hidden = s !== screen;
    window.scrollTo(0, 0);

    if (screen === "home") main.hide();
    if (screen === "catalog") { renderCatalog(); updateCatalogButton(); }
    if (screen === "form") { renderForm(); main.set("Отправить заявку", submit); }

    if (inTelegram && supports("6.1")) {
      if (BACK[screen]) tg.BackButton.show(); else tg.BackButton.hide();
    } else if (push) {
      history.pushState({ screen }, "");
    }
  }

  function back() {
    const prev = BACK[state.screen];
    if (prev) { haptic.tap(); go(prev, { push: false }); }
  }
  if (inTelegram && supports("6.1")) tg.BackButton.onClick(back);
  window.addEventListener("popstate", (e) => {
    if (!inTelegram) go((e.state && e.state.screen) || "home", { push: false });
  });

  // ---------------------------------------------------------------- Экран 1: Кто вы
  function renderHome() {
    const box = $("#segments");
    box.replaceChildren();
    for (const seg of state.data.segments) {
      box.append(
        el("button", {
          class: "segment", type: "button",
          onclick: () => {
            haptic.tap();
            state.segment = seg.id;
            state.filterBySegment = true;
            state.tab = "all";
            go("catalog");
          },
        },
        el("span", { class: "segment__emoji", text: seg.emoji }),
        el("span", { class: "segment__title", text: seg.title }),
        el("span", { class: "segment__hint", text: seg.hint }))
      );
    }
  }

  $("#show-all").addEventListener("click", () => {
    haptic.tap();
    state.filterBySegment = false;
    state.tab = "all";
    go("catalog");
  });

  // ---------------------------------------------------------------- Экран 2: Каталог
  function renderCatalog() {
    // Чип фильтра по сегменту
    const chipRow = $("#segment-chip");
    chipRow.replaceChildren();
    const seg = state.segment && segmentById(state.segment);
    if (seg && state.filterBySegment) {
      chipRow.append(el("button", {
        class: "chip", type: "button",
        onclick: () => { haptic.tap(); state.filterBySegment = false; renderCatalog(); },
      }, `${seg.emoji} Подходит для: ${seg.title} `, el("span", { class: "chip__x", text: "×" })));
    } else if (seg) {
      chipRow.append(el("button", {
        class: "chip chip--ghost", type: "button",
        onclick: () => { haptic.tap(); state.filterBySegment = true; renderCatalog(); },
      }, `Показать только для: ${seg.title}`));
    }

    // Вкладки
    const tabs = $("#tabs");
    tabs.replaceChildren();
    const allTabs = [{ id: "all", title: "Все" }, ...state.data.categories];
    for (const t of allTabs) {
      tabs.append(el("button", {
        class: "tab", type: "button", role: "tab",
        "aria-selected": String(state.tab === t.id),
        onclick: () => { haptic.tap(); state.tab = t.id; renderCatalog(); },
      }, t.short || t.title));
    }

    // Список услуг
    const list = $("#service-list");
    list.replaceChildren();
    const items = state.data.services.filter((s) =>
      (state.tab === "all" || s.category === state.tab) &&
      (!seg || !state.filterBySegment || s.segments.includes(seg.id))
    );
    for (const s of items) {
      const picked = state.selected.has(s.id);
      list.append(el("li", {}, el("button", {
        class: "service", type: "button", "aria-pressed": String(picked),
        onclick: (e) => {
          haptic.tap();
          if (state.selected.has(s.id)) state.selected.delete(s.id);
          else state.selected.add(s.id);
          e.currentTarget.setAttribute("aria-pressed", String(state.selected.has(s.id)));
          updateCatalogButton();
        },
      },
      el("span", { class: "service__body" },
        state.tab === "all" ? el("div", { class: "service__cat", text: categoryById(s.category).title }) : null,
        el("div", { class: "service__title", text: s.title }),
        el("div", { class: "service__desc", text: s.description })),
      el("span", { class: "check", "aria-hidden": "true", text: "✓" }))));
    }
    $("#empty").hidden = items.length > 0;
  }

  function updateCatalogButton() {
    const n = state.selected.size;
    main.set(n ? `Оставить заявку · ${n}` : "Оставить заявку", () => { haptic.tap(); go("form"); });
  }

  // ---------------------------------------------------------------- Экран 3: Заявка
  let prefilled = false;

  function renderForm() {
    // Подставляем имя и @username из Telegram (один раз)
    if (!prefilled && inTelegram && tg.initDataUnsafe && tg.initDataUnsafe.user) {
      const u = tg.initDataUnsafe.user;
      $("#f-name").value = [u.first_name, u.last_name].filter(Boolean).join(" ").slice(0, 80);
      if (u.username) $("#f-contact").value = "@" + u.username;
    }
    prefilled = true;

    const sel = $("#f-segment");
    sel.replaceChildren(el("option", { value: "", text: "Не указано" }));
    for (const s of state.data.segments) {
      sel.append(el("option", { value: s.id, text: s.title, selected: s.id === state.segment }));
    }

    renderPicked();
  }

  function renderPicked() {
    const box = $("#f-services");
    box.replaceChildren();
    for (const id of state.selected) {
      const s = serviceById(id);
      if (!s) continue;
      box.append(el("button", {
        class: "chip", type: "button", title: "Убрать",
        onclick: () => { haptic.tap(); state.selected.delete(id); renderPicked(); },
      }, s.title + " ", el("span", { class: "chip__x", text: "×" })));
    }
  }

  $("#f-segment").addEventListener("change", (e) => { state.segment = e.target.value || null; });
  $("#add-services").addEventListener("click", () => { haptic.tap(); go("catalog"); });
  $("#f-message").addEventListener("input", (e) => { $("#msg-count").textContent = e.target.value.length; });

  // Политику открываем во внешнем браузере, чтобы не потерять заполненную форму
  $("#privacy-link").addEventListener("click", (e) => {
    if (!inTelegram) return;
    e.preventDefault();
    tg.openLink(new URL("privacy.html", location.href).href);
  });

  function setError(name, text) {
    const err = document.querySelector(`.field__error[data-for="${name}"]`);
    if (err) err.textContent = text || "";
    const field = err && err.closest(".field");
    if (field) field.classList.toggle("invalid", Boolean(text));
  }

  function submit() {
    const name = $("#f-name").value.trim();
    const contact = $("#f-contact").value.trim();
    const message = $("#f-message").value.trim();
    const consent = $("#f-consent").checked;

    ["name", "contact", "consent", "message"].forEach((n) => setError(n, ""));
    let firstBad = null;
    if (name.length < 2) { setError("name", "Укажите имя"); firstBad = firstBad || "#f-name"; }
    if (contact.length < 3) { setError("contact", "Укажите @username или телефон"); firstBad = firstBad || "#f-contact"; }
    if (!consent) { setError("consent", "Нужно согласие на обработку данных"); firstBad = firstBad || "#f-consent"; }
    if (firstBad) {
      haptic.error();
      $(firstBad).scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }

    const seg = state.segment && segmentById(state.segment);
    const payload = {
      v: 1,
      name,
      contact,
      segment: seg ? seg.title : "",
      services: [...state.selected].map((id) => serviceById(id)).filter(Boolean).map((s) => s.title),
      budget: $("#f-budget").value,
      message,
      consent: true,
    };
    const json = JSON.stringify(payload);

    if (new TextEncoder().encode(json).length > MAX_BYTES) {
      setError("message", "Слишком длинно — сократите описание");
      haptic.error();
      return;
    }

    if (!inTelegram) {
      popup("Это предпросмотр в браузере. В Telegram эта заявка уйдёт боту:\n\n" + json);
      return;
    }

    haptic.ok();
    tg.sendData(json); // после успешной отправки Telegram сам закроет приложение

    // Если приложение не закрылось — значит, его открыли не кнопкой клавиатуры
    setTimeout(() => {
      popup("Не получилось отправить заявку. Закройте окно и откройте каталог кнопкой «📋 Каталог услуг» под полем ввода в чате с ботом.");
    }, 1500);
  }

  // ---------------------------------------------------------------- Старт
  function showNotice(text) {
    const box = $("#notice");
    box.replaceChildren(el("div", { class: "notice__box", text }));
    box.hidden = false;
  }

  async function start() {
    if (!inTelegram) {
      showNotice("Предпросмотр в браузере. Отправка заявок работает внутри Telegram.");
    }
    try {
      const res = await fetch("services.json?v=2", { cache: "no-cache" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      state.data = await res.json();
    } catch (err) {
      showNotice("Не удалось загрузить каталог. Проверьте интернет и откройте приложение ещё раз.");
      console.error(err);
      return;
    }
    renderHome();
    if (!inTelegram) history.replaceState({ screen: "home" }, "");
    go("home", { push: false });
  }

  start();
})();
