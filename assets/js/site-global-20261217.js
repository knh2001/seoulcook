/* SsamSsam by SeoulCook Artisan — site behaviour
   - site-wide language selection, carried by the lang query parameter
   - mobile navigation
   - scroll reveal
   - inquiry form: posts to FORM_ENDPOINT if configured, otherwise opens mail client
*/
(function () {
  'use strict';

  /* ---- CONFIG : replace with your Formspree / Basin endpoint when ready ---- */
  var FORM_ENDPOINT = '';                       // e.g. 'https://formspree.io/f/xxxxxxx'
  var FALLBACK_MAIL = 'export@seoulcook.com';   // used when FORM_ENDPOINT is empty
  /* ------------------------------------------------------------------------ */

  var LANG = 'ko';
  var html = document.documentElement;

  var STR = {
    ko: {
      sent: '문의가 접수되었습니다. 영업일 기준 72시간 내 회신드립니다.',
      mail: '메일 앱이 열립니다. 내용 확인 후 전송해 주세요.',
      err: '전송에 실패했습니다. export@seoulcook.com 으로 보내주세요.',
      soon: '2026년 11월 자사몰 오픈 예정입니다. 뉴스레터로 알려드릴게요.',
      copy: '주소가 복사되었습니다.',
      ph: '관심 품목, 예상 물량(MOQ), 희망 납기, 유통 채널을 적어주세요.'
    },
    en: {
      sent: 'Thank you — our team replies within 72 business hours.',
      mail: 'Your mail app will open. Please review and send.',
      err: 'Could not send. Please email export@seoulcook.com directly.',
      soon: 'Our online store opens November 2026. Join the list and we will tell you first.',
      copy: 'Copied to clipboard.',
      ph: 'Products of interest, target volume (MOQ), required lead time, retail channel.'
    }
  };
  var localeNames = {
    ko: '한국어', en: 'English', es: 'Español', zh: '简体中文', ja: '日本語',
    ar: 'العربية', fr: 'Français', de: 'Deutsch', it: 'Italiano'
  };
  var selector = document.getElementById('site-language');
  var dictionary = {};
  var nextRequest = 0;
  var localeFiles = {};
  var skip = '[data-ko],[data-agreement-language],script,style,template,noscript,textarea,svg,#site-language,#catalogue-language';

  function normalize(value) { return value.replace(/\s+/g, ' ').trim(); }
  function localized(value) {
    var key = normalize(value || '');
    var translation = Object.prototype.hasOwnProperty.call(dictionary, key) ? dictionary[key] : '';
    return translation ? value.replace(/\S[\s\S]*?\S(?=\s*$)|\S(?=\s*$)/, function () { return translation; }) : value;
  }
  function t(key) { return LANG === 'ko' ? STR.ko[key] : localized(STR.en[key]); }
  window.siteText = localized;

  var nodes = [];
  var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (var node = walker.nextNode(); node; node = walker.nextNode()) {
    if (normalize(node.nodeValue) && node.parentElement && !node.parentElement.closest(skip)) {
      nodes.push({ node: node, source: node.nodeValue });
    }
  }
  var attributes = [];
  document.querySelectorAll('[alt],[aria-label],[title]').forEach(function (element) {
    if (element.closest(skip)) return;
    ['alt', 'aria-label', 'title'].forEach(function (name) {
      if (element.hasAttribute(name)) attributes.push({ element: element, name: name, source: element.getAttribute(name) });
    });
  });

  function known(language) { return Object.prototype.hasOwnProperty.call(localeNames, language); }

  function preserveLanguageInLinks() {
    document.querySelectorAll('a[href]').forEach(function (link) {
      var href = link.getAttribute('href');
      if (!href || href.startsWith('#')) return;
      var url = new URL(href, location.href);
      if (url.origin !== location.origin || url.pathname.startsWith('/assets/') || link.hasAttribute('download') ||
          link.hasAttribute('data-catalogue-print') || !url.pathname.endsWith('/')) return;
      url.searchParams.set('lang', LANG);
      link.setAttribute('href', url.pathname + url.search + url.hash);
    });
  }

  function renderLanguage(language, translations, updateAddress) {
    LANG = language;
    dictionary = translations;
    nodes.forEach(function (item) {
      if (item.node.isConnected) item.node.nodeValue = localized(item.source);
    });
    attributes.forEach(function (item) {
      if (item.element.isConnected) item.element.setAttribute(item.name, localized(item.source));
    });
    html.lang = language;
    html.dir = language === 'ar' ? 'rtl' : 'ltr';

    document.querySelectorAll('[data-ko],[data-en]').forEach(function (element) {
      if (element.hasAttribute(LANG === 'ko' ? 'data-ko' : 'data-en')) element.removeAttribute('translate');
      else element.setAttribute('translate', 'no');
      if (element.hasAttribute('data-en')) element.lang = LANG === 'ko' ? 'en' : LANG;
    });
    document.querySelectorAll('[data-agreement-language]').forEach(function (element) {
      element.hidden = element.dataset.agreementLanguage !== LANG;
    });
    if (selector) {
      selector.value = LANG;
      selector.setAttribute('aria-label', LANG === 'ko' ? '언어 선택' : localized('Language'));
    }

    document.querySelectorAll('[data-t-ko]').forEach(function (element) {
      var value = element.getAttribute(LANG === 'ko' ? 'data-t-ko' : 'data-t-en');
      if (value === null) return;
      value = localized(value);
      if (element.tagName === 'OPTION') element.textContent = value;
      else if ('placeholder' in element) element.placeholder = value;
      else element.textContent = value;
    });

    var title = document.body.getAttribute(LANG === 'ko' ? 'data-title-ko' : 'data-title-en');
    if (title) document.title = localized(title);
    var description = document.body.getAttribute(LANG === 'ko' ? 'data-desc-ko' : 'data-desc-en');
    var meta = document.querySelector('meta[name="description"]');
    if (description && meta) meta.setAttribute('content', localized(description));
    preserveLanguageInLinks();

    if (updateAddress) {
      var url = new URL(location.href);
      url.searchParams.set('lang', LANG);
      url.searchParams.delete('agreement');
      history.replaceState(null, '', url);
    }
    document.dispatchEvent(new CustomEvent('site-language-changed', { detail: LANG }));
  }

  function setLang(language, updateAddress) {
    if (!known(language)) language = 'en';
    var request = ++nextRequest;
    if (language === 'ko' || language === 'en') {
      renderLanguage(language, {}, updateAddress);
      return Promise.resolve(language);
    }
    if (!localeFiles[language]) {
      localeFiles[language] = fetch('/assets/i18n/20261217/' + language + '.json')
        .then(function (response) {
          if (!response.ok) throw new Error('Language file unavailable');
          return response.json();
        }).catch(function (error) {
          delete localeFiles[language];
          throw error;
        });
    }
    return localeFiles[language].then(function (translations) {
      if (request === nextRequest) renderLanguage(language, translations, updateAddress);
      return language;
    }).catch(function () {
      if (request === nextRequest) {
        renderLanguage('en', {}, false);
        toast('This language is temporarily unavailable. Please try again.');
      }
      return 'en';
    });
  }
  if (selector) selector.addEventListener('change', function () { setLang(selector.value, true); });
  var params = new URLSearchParams(location.search);
  var requested = params.get('lang') || params.get('agreement');
  var browserLanguage = (navigator.language || 'ko').slice(0, 2);
  var initial = known(requested) ? requested : (known(browserLanguage) ? browserLanguage : 'en');
  window.siteLanguageReady = setLang(initial, false);

  /* ---------------- mobile nav ---------------- */
  var burger = document.getElementById('burger');
  var nav = document.getElementById('nav');
  if (burger && nav) {
    burger.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      burger.setAttribute('aria-expanded', String(open));
    });
    nav.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', function () {
        nav.classList.remove('open');
        burger.setAttribute('aria-expanded', 'false');
      });
    });
  }

  /* ---------------- toast ---------------- */
  var tEl = document.getElementById('toast'), tTimer;
  function toast(msg) {
    if (!tEl) return;
    tEl.textContent = msg;
    tEl.classList.add('on');
    clearTimeout(tTimer);
    tTimer = setTimeout(function () { tEl.classList.remove('on'); }, 3400);
  }
  window.toast = toast;
  window.notifySoon = function (e) { if (e) e.preventDefault(); toast(t('soon')); };

  /* ---------------- scroll reveal ---------------- */
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); }
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.06 });
    document.querySelectorAll('.rv').forEach(function (el) { io.observe(el); });
  } else {
    document.querySelectorAll('.rv').forEach(function (el) { el.classList.add('in'); });
  }

  /* ---------------- forms ---------------- */
  document.querySelectorAll('form[data-inquiry]').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var fd = new FormData(form);
      var btn = form.querySelector('button[type="submit"]');

      if (FORM_ENDPOINT) {
        if (btn) btn.disabled = true;
        fetch(FORM_ENDPOINT, { method: 'POST', body: fd, headers: { Accept: 'application/json' } })
          .then(function (r) {
            if (!r.ok) throw new Error('bad status');
            form.reset(); setLang(LANG, false); toast(t('sent'));
          })
          .catch(function () { toast(t('err')); })
          .then(function () { if (btn) btn.disabled = false; });
        return;
      }

      var lines = [];
      fd.forEach(function (v, k) { if (String(v).trim()) lines.push(k + ': ' + v); });
      var subject = '[Website Inquiry] ' + (fd.get('company') || fd.get('name') || 'SsamSsam');
      location.href = 'mailto:' + FALLBACK_MAIL +
        '?subject=' + encodeURIComponent(subject) +
        '&body=' + encodeURIComponent(lines.join('\n'));
      toast(t('mail'));
    });
  });

  /* ---------------- footer year ---------------- */
  var y = document.getElementById('yr');
  if (y) y.textContent = new Date().getFullYear();
})();
