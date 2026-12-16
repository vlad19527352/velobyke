/* ==========================================================================
   «Велобайк» — личный кабинет клиента.
   Блоки: сессия → вход по коду → список своих заявок.
   Текст заявок выводится через textContent: чужая разметка не исполняется.
   ========================================================================== */
(function () {
  'use strict';

  var STORAGE_KEY = 'velobike.tokens';

  var loginPanel = document.getElementById('login-panel');
  var listPanel = document.getElementById('list-panel');

  var emailForm = document.getElementById('email-form');
  var emailInput = document.getElementById('email');
  var emailBtn = document.getElementById('email-btn');
  var emailError = document.getElementById('email-error');

  var codeForm = document.getElementById('code-form');
  var codeInput = document.getElementById('code');
  var codeBtn = document.getElementById('code-btn');
  var codeError = document.getElementById('code-error');
  var codeHint = document.getElementById('code-hint');
  var backBtn = document.getElementById('back-btn');

  var listNode = document.getElementById('request-list');
  var emptyNote = document.getElementById('empty-note');
  var guestNote = document.getElementById('guest-note');
  var who = document.getElementById('who');
  var logoutBtn = document.getElementById('logout-btn');
  var refreshBtn = document.getElementById('refresh-btn');
  var ttl = document.getElementById('ttl');

  var pendingEmail = '';

  /* ------------------------------------------------------------------------
     1. Коды заявок, сохранённые этим браузером
     ------------------------------------------------------------------------ */
  function savedTokens() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      var list = raw ? JSON.parse(raw) : [];
      return Array.isArray(list) ? list.filter(function (t) { return typeof t === 'string'; }) : [];
    } catch (e) {
      return [];
    }
  }

  function rememberToken(token) {
    if (typeof token !== 'string' || token.length < 20) { return; }
    var list = savedTokens();
    if (list.indexOf(token) === -1) {
      list.push(token);
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(list)); } catch (e) { /* приватный режим */ }
    }
  }

  /* ------------------------------------------------------------------------
     2. Панели
     ------------------------------------------------------------------------ */
  function show(panel) {
    [loginPanel, listPanel].forEach(function (node) {
      node.hidden = node !== panel;
    });
  }

  function setError(node, input, message) {
    node.textContent = message;
    node.hidden = false;
    if (input) {
      input.setAttribute('aria-invalid', 'true');
    }
  }

  function clearError(node, input) {
    node.textContent = '';
    node.hidden = true;
    if (input) {
      input.removeAttribute('aria-invalid');
    }
  }

  /* ------------------------------------------------------------------------
     3. Сессия: кто вошёл
     ------------------------------------------------------------------------ */
  function loadSession() {
    return fetch('/api/client/me', { headers: { Accept: 'application/json' } })
      .then(function (response) { return response.json(); })
      .then(function (data) {
        if (data.authorized) {
          who.textContent = data.email;
          who.hidden = false;
          logoutBtn.hidden = false;
          show(listPanel);
          loadRequests();
        } else {
          who.hidden = true;
          logoutBtn.hidden = true;
          show(loginPanel);
          // Гость тоже может видеть заявки этого браузера.
          loadRequests();
        }
      })
      .catch(function () {
        show(loginPanel);
        setError(emailError, emailInput, 'Сервис не отвечает. Запущен ли сервер?');
      });
  }

  /* ------------------------------------------------------------------------
     4. Список заявок
     ------------------------------------------------------------------------ */
  function loadRequests() {
    return fetch('/api/my/requests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ tokens: savedTokens() })
    })
      .then(function (response) { return response.json(); })
      .then(function (data) {
        render(data.items || [], data.client);
      })
      .catch(function () {
        render([], null);
      });
  }

  function render(items, client) {
    listNode.innerHTML = '';

    var guest = !client;
    guestNote.hidden = !guest || items.length === 0;

    if (!items.length) {
      emptyNote.hidden = false;
      // Гостю с пустым списком полезнее сразу предложить вход.
      if (guest) {
        show(loginPanel);
      }
      return;
    }

    emptyNote.hidden = true;
    show(listPanel);

    items.forEach(function (item) {
      listNode.appendChild(buildCard(item));
    });
  }

  function text(tag, className, value) {
    var node = document.createElement(tag);
    node.className = className;
    node.textContent = value == null ? '' : String(value);
    return node;
  }

  // Как в админке: «Имя: <b>значение</b>» — стили уже есть в admin.css.
  function metaPair(label, value) {
    var node = document.createElement('span');
    node.appendChild(document.createTextNode(label + ': '));
    var strong = document.createElement('b');
    strong.textContent = value == null ? '' : String(value);
    node.appendChild(strong);
    return node;
  }

  function formatDate(raw) {
    if (!raw) { return ''; }
    var date = new Date(raw);
    if (isNaN(date.getTime())) { return String(raw); }
    return date.toLocaleString('ru-RU', {
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit'
    });
  }

  function buildBadge(item) {
    var badge = document.createElement('span');
    badge.className = 'request-badge';

    if (item.status === 'classified') {
      badge.classList.add('is-ok');
    } else if (item.status === 'limit') {
      badge.classList.add('is-limit');
    } else {
      badge.classList.add('is-warn');
    }

    badge.textContent = item.status_label || item.status;
    return badge;
  }

  function buildCard(item) {
    var card = document.createElement('li');
    card.className = 'request-card';

    var head = document.createElement('div');
    head.className = 'request-head';
    head.appendChild(text('span', 'request-number', 'Заявка №' + item.id));
    head.appendChild(text('span', 'request-date', formatDate(item.created_at)));
    head.appendChild(buildBadge(item));
    card.appendChild(head);

    card.appendChild(text('p', 'request-subject', item.subject));
    card.appendChild(text('p', 'request-body', item.body));

    var meta = document.createElement('div');
    meta.className = 'request-meta';
    meta.appendChild(metaPair('Имя', item.name));
    meta.appendChild(metaPair('Контакт', item.contact));
    if (item.category) {
      meta.appendChild(metaPair('Категория', item.category));
    }
    card.appendChild(meta);

    if (item.summary) {
      card.appendChild(text('p', 'request-summary', item.summary));
    }

    return card;
  }

  /* ------------------------------------------------------------------------
     5. Шаг 1: запросить код
     ------------------------------------------------------------------------ */
  emailForm.addEventListener('submit', function (event) {
    event.preventDefault();
    clearError(emailError, emailInput);

    var email = emailInput.value.trim();
    if (!/^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,20}$/.test(email)) {
      setError(emailError, emailInput, 'Проверьте адрес почты — например, name@mail.ru');
      emailInput.focus();
      return;
    }

    emailBtn.disabled = true;
    emailBtn.textContent = 'Отправляем…';

    fetch('/api/client/code', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ email: email })
    })
      .then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          return { status: response.status, data: data };
        });
      })
      .then(function (result) {
        if (result.status !== 200) {
          setError(emailError, emailInput, result.data.detail || 'Не удалось отправить код.');
          return;
        }

        pendingEmail = email;
        codeHint.textContent = 'Код отправлен на ' + email + '. Проверьте почту и папку «Спам».';
        if (result.data.minutes) {
          ttl.textContent = String(result.data.minutes);
        }
        emailForm.hidden = true;
        codeForm.hidden = false;
        codeInput.value = '';
        codeInput.focus();
      })
      .catch(function () {
        setError(emailError, emailInput, 'Сервис не отвечает. Попробуйте ещё раз.');
      })
      .then(function () {
        emailBtn.disabled = false;
        emailBtn.textContent = 'Получить код';
      });
  });

  /* ------------------------------------------------------------------------
     6. Шаг 2: проверить код и войти
     ------------------------------------------------------------------------ */
  codeForm.addEventListener('submit', function (event) {
    event.preventDefault();
    clearError(codeError, codeInput);

    var code = codeInput.value.replace(/\D/g, '');
    if (code.length !== 6) {
      setError(codeError, codeInput, 'Код — шесть цифр из письма.');
      codeInput.focus();
      return;
    }

    codeBtn.disabled = true;
    codeBtn.textContent = 'Проверяем…';

    fetch('/api/client/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ email: pendingEmail, code: code, tokens: savedTokens() })
    })
      .then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (data) {
          return { status: response.status, data: data };
        });
      })
      .then(function (result) {
        if (result.status !== 200) {
          setError(codeError, codeInput, result.data.detail || 'Не удалось войти.');
          return;
        }

        codeForm.hidden = true;
        emailForm.hidden = false;
        emailInput.value = '';
        loadSession();
      })
      .catch(function () {
        setError(codeError, codeInput, 'Сервис не отвечает. Попробуйте ещё раз.');
      })
      .then(function () {
        codeBtn.disabled = false;
        codeBtn.textContent = 'Войти';
      });
  });

  backBtn.addEventListener('click', function () {
    codeForm.hidden = true;
    emailForm.hidden = false;
    clearError(codeError, codeInput);
    emailInput.focus();
  });

  codeInput.addEventListener('input', function () {
    codeInput.value = codeInput.value.replace(/\D/g, '').slice(0, 6);
  });

  /* ------------------------------------------------------------------------
     7. Выход и обновление
     ------------------------------------------------------------------------ */
  logoutBtn.addEventListener('click', function () {
    fetch('/api/client/logout', { method: 'POST', headers: { Accept: 'application/json' } })
      .then(function () { loadSession(); })
      .catch(function () { loadSession(); });
  });

  refreshBtn.addEventListener('click', function () {
    loadRequests();
  });

  document.getElementById('login-link').addEventListener('click', function (event) {
    event.preventDefault();
    show(loginPanel);
    emailInput.focus();
  });

  /* ------------------------------------------------------------------------
     8. Старт. Код из адреса #token=... — на случай, если человек открыл
        ссылку с другого устройства.
     ------------------------------------------------------------------------ */
  (function start() {
    var match = /(?:^|[#&])token=([A-Za-z0-9_-]{20,64})/.exec(location.hash || '');
    if (match) {
      rememberToken(match[1]);
      history.replaceState(null, '', location.pathname + location.search);
    }
    loadSession();
  })();
})();
