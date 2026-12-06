/* SecondFactor.ai — the "$5 of free credit" card in the bottom-right corner.
   New accounts get $5 of free credit, as the signup page at app.secondfactor.ai says. The card is
   loaded with `defer` after js/analytics.js, waits until the visitor has answered the analytics
   banner (so the two never stack), and then appears after 8 seconds or once the visitor scrolls
   past the first screen. It never shows on the legal or support pages.

   Choices are remembered in localStorage under "sf-offer": "Claim $5" and "Not interested" hide
   it for good; "Remind me later", or Escape while the card has focus, hide it for 7 days. When
   storage is blocked, the card simply shows again on the next page load. */
(function () {
  var KEY = 'sf-offer', SNOOZE_MS = 7 * 24 * 60 * 60 * 1000;
  var SIGNUP = 'https://app.secondfactor.ai/signup';
  if (/^\/(privacy|terms|support)\//.test(window.location.pathname)) return;

  function read() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function write(value) { try { localStorage.setItem(KEY, value); } catch (e) {} }
  var saved = read();
  if (saved === 'claimed' || saved === 'dismissed') return;
  if (saved && Number(saved) > Date.now()) return; // snoozed until this time

  var card = null;
  function snooze() { return String(Date.now() + SNOOZE_MS); }
  function hide(value) { write(value); if (card) { card.remove(); card = null; } }

  function show() {
    if (card) return;
    card = document.createElement('aside');
    card.className = 'sf-offer';
    card.setAttribute('aria-label', 'Free credit offer');
    card.innerHTML =
      '<p class="sf-offer-e">Free credit</p>' +
      '<p class="sf-offer-big"><b>$5</b> of free credit</p>' +
      '<p class="sf-offer-t">Sign up and send real OTPs on WhatsApp and SMS, from the playground or the API.</p>' +
      '<div class="sf-offer-a">' +
        '<a class="sf-offer-claim" href="' + SIGNUP + '" target="_blank" rel="noopener" data-offer="claim">Claim $5</a>' +
        '<button type="button" class="sf-offer-b" data-offer="later">Remind me later</button>' +
        '<button type="button" class="sf-offer-b" data-offer="dismiss">Not interested</button>' +
      '</div>';
    card.addEventListener('click', function (e) {
      var el = e.target.closest('[data-offer]');
      if (!el) return;
      var action = el.getAttribute('data-offer');
      // The claim link still opens the signup page in a new tab; the card just goes away.
      hide(action === 'claim' ? 'claimed' : action === 'later' ? snooze() : 'dismissed');
    });
    card.addEventListener('keydown', function (e) { if (e.key === 'Escape') hide(snooze()); });
    document.body.appendChild(card);
  }

  function whenConsentAnswered(fn) {
    if (!document.querySelector('.sf-consent')) return fn();
    var watch = new MutationObserver(function () {
      if (!document.querySelector('.sf-consent')) { watch.disconnect(); fn(); }
    });
    watch.observe(document.body, { childList: true });
  }

  var timer = setTimeout(go, 8000);
  function onScroll() { if (window.scrollY > window.innerHeight * 0.6) go(); }
  function go() {
    clearTimeout(timer);
    window.removeEventListener('scroll', onScroll);
    whenConsentAnswered(show);
  }
  window.addEventListener('scroll', onScroll, { passive: true });
})();
