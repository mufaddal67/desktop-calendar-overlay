/* Desktop Calendar — site script.
   Small, readable helpers. No libraries. */

(function () {
  'use strict';

  var REPO = 'https://github.com/mufaddal67/desktop-calendar-overlay';
  var RELEASES = REPO + '/releases/latest';
  var ASSETS = {
    win: 'DesktopCalendar-Windows.exe',
    mac: 'DesktopCalendar-macOS.zip'
  };

  /* ---------- Live version ----------
     Shows the tag of the newest release, so the number stays right. */
  var versionEl = document.querySelector('[data-version]');
  if (versionEl && window.fetch) {
    fetch('https://api.github.com/repos/mufaddal67/desktop-calendar-overlay/releases/latest')
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data || !data.tag_name) return;
        versionEl.textContent = String(data.tag_name).replace(/^v/i, '');
      })
      .catch(function () {});
  }

  /* ---------- OS detection ---------- */
  function detectOS() {
    var ua = navigator.userAgent || '';
    var platform = navigator.platform || '';
    if (/Mac|iPhone|iPad|iPod/i.test(platform) || /Mac OS X/i.test(ua)) return 'mac';
    if (/Win/i.test(platform) || /Windows/i.test(ua)) return 'win';
    return 'other';
  }

  var os = detectOS();

  document.querySelectorAll('[data-download-label]').forEach(function (el) {
    el.textContent = os === 'mac' ? 'Download for macOS'
      : os === 'win' ? 'Download for Windows'
      : 'Download the app';
  });

  document.querySelectorAll('[data-os]').forEach(function (card) {
    if (card.getAttribute('data-os') === os) card.classList.add('is-os');
  });

  /* ---------- Calendar render ---------- */
  var MONTHS = ['January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'];

  /* Local mock events. Same day numbers work for any month. */
  var EVENTS = {
    3: ['#c1442e', '9:00', 'Standup'],
    7: ['#d9c489', '13:00', 'Design sync'],
    11: ['#3f5d4b', '11:30', '1:1 with Sam'],
    12: ['#c1442e', '—', 'Submit report'],
    16: ['#3f5d4b', '9:30', 'Team standup'],
    18: ['#d9c489', '12:30', 'Lunch'],
    22: ['#2f5d8a', '15:00', 'Review'],
    24: ['#c1442e', '—', 'Dentist'],
    28: ['#3f5d4b', '10:00', 'Retro']
  };

  function buildCalendar(root) {
    var monthKey = root.getAttribute('data-month') || '2026-12';
    var parts = monthKey.split('-');
    var year = parseInt(parts[0], 10);
    var month = parseInt(parts[1], 10) - 1;

    var first = new Date(year, month, 1);
    var startOffset = (first.getDay() + 6) % 7; // Monday first
    var daysInMonth = new Date(year, month + 1, 0).getDate();
    var daysPrev = new Date(year, month, 0).getDate();
    var today = 12; // the "today" shown in the preview

    var html = '<div class="cal-top"><b>' + MONTHS[month] + ' ' + year +
      '</b><span class="cal-nav">&#8249;&nbsp;&#8250;</span></div>';
    html += '<div class="cal-week">';
    ['M', 'T', 'W', 'T', 'F', 'S', 'S'].forEach(function (d) {
      html += '<span>' + d + '</span>';
    });
    html += '</div><div class="cal-days">';

    for (var i = 0; i < startOffset; i++) {
      html += '<span class="cd is-out">' + (daysPrev - startOffset + i + 1) + '</span>';
    }
    for (var d = 1; d <= daysInMonth; d++) {
      var dow = (startOffset + d - 1) % 7;
      var cls = 'cd';
      if (dow > 4) cls += ' is-weekend';
      if (d === today) cls += ' is-today';
      if (EVENTS[d]) cls += ' has-ev';
      html += '<span class="' + cls + '">' + d + '</span>';
    }
    var total = startOffset + daysInMonth;
    var rest = (7 - (total % 7)) % 7;
    for (var n = 1; n <= rest; n++) {
      html += '<span class="cd is-out">' + n + '</span>';
    }
    html += '</div>';

    var shown = [16, 18, 22];
    html += '<div class="cal-events">';
    shown.forEach(function (day) {
      var e = EVENTS[day];
      html += '<div class="cal-ev"><i style="background:' + e[0] + '"></i><b>' +
        e[1] + '</b><span>' + e[2] + '</span></div>';
    });
    html += '</div>';

    root.innerHTML = html;
  }

  document.querySelectorAll('[data-cal]').forEach(buildCalendar);

  /* ---------- Nav ---------- */
  var nav = document.getElementById('nav');
  var menuBtn = document.getElementById('menuBtn');
  var mobileNav = document.getElementById('mobileNav');

  function onScroll() {
    if (!nav) return;
    nav.classList.toggle('is-stuck', window.scrollY > 24);
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  if (menuBtn && mobileNav) {
    menuBtn.addEventListener('click', function () {
      var open = mobileNav.classList.toggle('is-open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    mobileNav.querySelectorAll('a').forEach(function (a) {
      a.addEventListener('click', function () {
        mobileNav.classList.remove('is-open');
        menuBtn.setAttribute('aria-expanded', 'false');
      });
    });
  }

  /* ---------- Reveal on scroll ---------- */
  var revealItems = document.querySelectorAll('[data-reveal]');
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('in');
          io.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -60px 0px' });
    revealItems.forEach(function (el) { io.observe(el); });
  } else {
    revealItems.forEach(function (el) { el.classList.add('in'); });
  }

  /* ---------- Layout preview tabs ---------- */
  var tabs = document.querySelectorAll('[data-layout-tab]');
  var stageWindow = document.querySelector('[data-stage-window]');
  var panels = document.querySelectorAll('[data-layout-panel]');

  tabs.forEach(function (tab) {
    tab.addEventListener('click', function () {
      var name = tab.getAttribute('data-layout-tab');
      tabs.forEach(function (t) {
        var on = t === tab;
        t.classList.toggle('is-on', on);
        t.setAttribute('aria-selected', on ? 'true' : 'false');
      });
      if (stageWindow) {
        stageWindow.setAttribute('data-layout', name);
        var cal = stageWindow.querySelector('[data-cal]');
        if (cal) cal.classList.toggle('is-open', name === 'tray');
      }
      panels.forEach(function (p) {
        p.classList.toggle('is-on', p.getAttribute('data-layout-panel') === name);
      });
    });
  });

  /* Tray preview: click the tray icon to open and close the widget. */
  if (stageWindow) {
    var trayIcon = stageWindow.querySelector('.tray-calendar');
    var stageCal = stageWindow.querySelector('[data-cal]');
    if (trayIcon && stageCal) {
      trayIcon.addEventListener('click', function () {
        if (stageWindow.getAttribute('data-layout') !== 'tray') return;
        stageCal.classList.toggle('is-open');
      });
    }
  }
})();
