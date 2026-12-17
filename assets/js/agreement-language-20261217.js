(function () {
  'use strict';
  var article = document.getElementById('fengshan-agreement');
  if (!article) return;

  var selector = document.getElementById('agreement-language');
  var switcher = selector.closest('label');
  var copy = article.querySelectorAll('[data-agreement-language]');
  var languages = Array.from(selector.options, function (option) { return option.value; });

  function siteLanguage() {
    return document.documentElement.lang === 'en' ? 'en' : 'ko';
  }

  function showLanguage(language) {
    copy.forEach(function (item) {
      item.hidden = item.dataset.agreementLanguage !== language;
    });
    selector.value = language;
    article.dataset.agreementLocalized = '';
    switcher.hidden = false;
  }

  var requested = new URLSearchParams(window.location.search).get('agreement');
  showLanguage(languages.includes(requested) ? requested : siteLanguage());

  selector.addEventListener('change', function () { showLanguage(selector.value); });
  new MutationObserver(function () { showLanguage(siteLanguage()); })
    .observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
})();
