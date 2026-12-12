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

  /* Local mock events. Same day numbers work for any month.
     Colours are the app's default task palette. */
  var EVENTS = {
    3: [['#5b8cff', 'Standup']],
    7: [['#ffb547', 'Design sync']],
    9: [['#2ec5d3', 'Ship v1.4']],
    11: [['#3ecf8e', '1:1 with Sam']],
    12: [['#3ecf8e', 'Design review'], ['#ff6b6b', 'Gym']],
    16: [['#5b8cff', 'Team standup']],
    18: [['#ffb547', 'Lunch with Sam']],
    22: [['#b07cff', 'Dentist']],
    28: [['#3ecf8e', 'Retro']]
  };
  var WEEKDAYS = ['SUNDAY', 'MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY'];

  /* Draws the widget the same way the app does: clock and date line, month
     title with Today and round arrows, then outlined day tiles. */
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
    var todayCol = (startOffset + today - 1) % 7;
    var dayName = WEEKDAYS[new Date(year, month, today).getDay()];

    var html = '<div class="cal-clock"><b>9:41</b><span><i></i><em>' + dayName +
      '</em>&nbsp;·&nbsp;' + today + ' ' + MONTHS[month].toUpperCase() + '</span></div>';
    html += '<div class="cal-top"><b>' + MONTHS[month].toUpperCase() + ' <em>' + year + '</em></b>' +
      '<span class="cal-ctrl"><span class="pill">Today</span>' +
      '<span class="rnd">&#8249;</span><span class="rnd">&#8250;</span></span></div>';
    html += '<div class="cal-week">';
    ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'].forEach(function (d, i) {
      var c = i === todayCol ? ' class="is-now"' : (i > 4 ? ' class="is-wknd"' : '');
      html += '<span' + c + '>' + d + '</span>';
    });
    html += '</div><div class="cal-days">';

    for (var i = 0; i < startOffset; i++) {
      html += '<span class="cd is-out"><span class="n">' + (daysPrev - startOffset + i + 1) + '</span></span>';
    }
    for (var d = 1; d <= daysInMonth; d++) {
      var dow = (startOffset + d - 1) % 7;
      var cls = 'cd';
      if (dow > 4) cls += ' is-weekend';
      if (d === today) cls += ' is-today';
      html += '<span class="' + cls + '"><span class="n">' + d + '</span>';
      (EVENTS[d] || []).forEach(function (e) {
        html += '<i class="ev" style="--c:' + e[0] + '">' + e[1] + '</i>';
      });
      html += '</span>';
    }
    var total = startOffset + daysInMonth;
    var rest = (7 - (total % 7)) % 7;
    for (var n = 1; n <= rest; n++) {
      html += '<span class="cd is-out"><span class="n">' + n + '</span></span>';
    }
    html += '</div><div class="cal-status"><i></i>Synced 9:41</div>';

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
