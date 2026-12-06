/*!
 * nav-drawer.js —— 顶栏汉堡抽屉（V0.68.0）
 *
 * 用法：<script src="/static/nav-drawer.js" defer></script>
 *
 * 行为：
 * - 桌面端（≥769px）：保持横排显示，无副作用
 * - 移动端（≤768px）：在 .topnav 注入汉堡按钮 + 抽屉；点击展开 .links
 * - 点击链接 / 点击遮罩 / Esc / 路由跳转后自动关闭
 * - 抽屉开关触发 TL.track('nav_drawer_open' / 'nav_drawer_select')
 *
 * 设计：纯原生（无 framework），复用现 .topnav 结构，不改 HTML
 */
(function () {
  'use strict';

  var MQ = '(max-width: 768px)';
  var STATE_OPEN = 'pmNavDrawerOpen';

  function injectStyle() {
    if (document.getElementById('navDrawerStyle')) return;
    var css = [
      '@media ' + MQ + ' {',
      '  .topnav { flex-wrap: nowrap !important; }',
      '  .topnav .links {',
      '    display: none !important;',
      '  }',
      '  .topnav .nav-toggle {',
      '    display: inline-flex !important;',
      '  }',
      '  body.pm-drawer-open { overflow: hidden; }',
      '  body.pm-drawer-open .pm-drawer {',
      '    transform: translateX(0);',
      '  }',
      '  body.pm-drawer-open .pm-drawer-mask {',
      '    opacity: 1; pointer-events: auto;',
      '  }',
      '}',
      '.topnav .nav-toggle {',
      '  display: none;',
      '  align-items: center; justify-content: center;',
      '  background: rgba(255,255,255,.1); color: #d6d9dd;',
      '  border: 1px solid rgba(255,255,255,.18); border-radius: 8px;',
      '  width: 36px; height: 36px; font-size: 18px; cursor: pointer;',
      '  margin-left: 4px; padding: 0; line-height: 1;',
      '}',
      '.topnav .nav-toggle:hover { background: rgba(255,255,255,.2); color: #fff; }',
      '.pm-drawer-mask {',
      '  position: fixed; inset: 0; background: rgba(0,0,0,.45);',
      '  opacity: 0; pointer-events: none; transition: opacity .18s ease;',
      '  z-index: 200;',
      '}',
      '.pm-drawer {',
      '  position: fixed; top: 0; right: 0; bottom: 0;',
      '  width: 280px; max-width: 80vw; background: #1f2329;',
      '  box-shadow: -4px 0 12px rgba(0,0,0,.3);',
      '  transform: translateX(100%); transition: transform .22s ease;',
      '  z-index: 201; padding: 16px; overflow-y: auto;',
      '}',
      '.pm-drawer .pm-drawer-title {',
      '  color: #f5d97a; font-weight: 700; font-size: 15px;',
      '  margin-bottom: 12px; padding-bottom: 8px;',
      '  border-bottom: 1px solid rgba(255,255,255,.1);',
      '}',
      '.pm-drawer .pm-drawer-links { display: flex; flex-direction: column; gap: 4px; }',
      // V0.128.7：抽屉里按「场景 → 子页」分组（此前只有 8 个场景，
      // 移动端发现不了 15 个子页 —— 如 /crisis-fit、/scoring、/review）。
      // ⚠ 组内必须是 **flex 列** —— <a> 默认 inline ⇒ 不加这句子页会**横排**并互相叠字
      //   （V0.128.7 实测踩到：截图里 6 个子页挤成两行压在一起）。
      '.pm-drawer-group {',
      '  display: flex; flex-direction: column; gap: 2px;',
      '  margin: 2px 0 4px 16px; padding-left: 8px;',
      '  border-left: 1px solid rgba(255,255,255,.10);',
      '}',
      '.pm-drawer-links a.pm-sub {',
      '  padding: 9px 12px; font-size: 13px; color: #c3c8ce;',
      '}',
      '.pm-drawer .pm-drawer-links a {',
      '  color: #d6d9dd; text-decoration: none;',
      '  padding: 12px 14px; border-radius: 8px; font-size: 14px;',
      '}',
      '.pm-drawer .pm-drawer-links a:hover { background: rgba(255,255,255,.1); color: #fff; }',
      '.pm-drawer .pm-drawer-links a.active {',
      '  background: #c9a227; color: #1f2329; font-weight: 600;',
      '}',
      '.pm-drawer .pm-drawer-hint {',
      '  margin-top: 16px; padding-top: 12px;',
      '  border-top: 1px solid rgba(255,255,255,.1);',
      '  font-size: 12px; color: #9aa0a6;',
      '}'
    ].join('\n');
    var el = document.createElement('style');
    el.id = 'navDrawerStyle';
    el.textContent = css;
    document.head.appendChild(el);
  }

  function open() {
    document.body.classList.add('pm-drawer-open');
    try { sessionStorage.setItem(STATE_OPEN, '1'); } catch (e) { /* 静默 */ }
    if (window.TL) window.TL.track('nav_drawer_open', {});
  }

  function close() {
    document.body.classList.remove('pm-drawer-open');
    try { sessionStorage.removeItem(STATE_OPEN); } catch (e) { /* 静默 */ }
  }

  function toggle() {
    if (document.body.classList.contains('pm-drawer-open')) close();
    else open();
  }

  function build() {
    var nav = document.querySelector('.topnav');
    var linksEl = nav && nav.querySelector('.links');
    if (!nav || !linksEl) return;

    // 1. 汉堡按钮
    if (!nav.querySelector('.nav-toggle')) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'nav-toggle';
      btn.setAttribute('aria-label', '打开导航菜单');
      btn.title = '导航菜单';
      btn.innerHTML = '☰';
      btn.addEventListener('click', toggle);
      // 紧贴品牌右侧（在 .links 之前）
      // 注意：.links 是 .topnav-row 的子节点（不是 .topnav 的直接子节点），
      // 必须插到 linksEl.parentNode 而不是 nav，否则 NotFoundError。
      linksEl.parentNode.insertBefore(btn, linksEl);
    }

    // 2. 抽屉 + 遮罩
    if (!document.querySelector('.pm-drawer')) {
      var mask = document.createElement('div');
      mask.className = 'pm-drawer-mask';
      mask.addEventListener('click', close);
      document.body.appendChild(mask);

      var drawer = document.createElement('aside');
      drawer.className = 'pm-drawer';
      drawer.setAttribute('aria-label', '主导航');
      var brand = nav.querySelector('.brand');
      var brandText = brand ? brand.textContent.trim() : '导航';

      // V0.128.7：改成**从 SCENES 派生「场景 + 子页」分组**。
      // ⚠ 此前是「拷贝 .links 的所有 a」⇒ 抽屉里只有 **8 个场景**，
      //   15 个子页（/crisis-fit、/scoring、/review …）在移动端**发现不了**。
      // ⚠ 标签用 `data-i18n` + 兜底 fb（与顶栏同一套写法）⇒ i18n.apply() 会翻译它。
      var scenes = (window.PM_Topnav && window.PM_Topnav.SCENES) || null;
      var linkHtml = '';
      if (scenes && scenes.length) {
        var path = window.location.pathname;
        var cur = null;
        var i2, j2;
        for (i2 = 0; i2 < scenes.length && !cur; i2++) {
          var sc = scenes[i2];
          if (sc.activeFor && sc.activeFor.indexOf(path) >= 0) { cur = sc; }
          if (!cur && sc.subpages) {
            for (j2 = 0; j2 < sc.subpages.length; j2++) {
              if (sc.subpages[j2].activeFor && sc.subpages[j2].activeFor.indexOf(path) >= 0) { cur = sc; break; }
            }
          }
        }
        for (i2 = 0; i2 < scenes.length; i2++) {
          var s2 = scenes[i2];
          var active2 = (cur && cur.key === s2.key) ? ' active' : '';
          linkHtml += '<a href="' + s2.path + '" class="pm-scene' + active2 + '" data-scene="' + s2.key + '">' +
            '<span class="nav-ico" aria-hidden="true">' + s2.ico + '</span>' +
            '<span data-i18n="' + s2.i18n + '">' + s2.fb + '</span>' +
            '</a>';
          if (s2.subpages && s2.subpages.length) {
            linkHtml += '<div class="pm-drawer-group">';
            for (j2 = 0; j2 < s2.subpages.length; j2++) {
              var sp = s2.subpages[j2];
              var spActive = (sp.activeFor && sp.activeFor.indexOf(path) >= 0) ? ' active' : '';
              linkHtml += '<a href="' + sp.path + '" class="pm-sub' + spActive + '">' +
                '<span class="nav-ico" aria-hidden="true">' + (sp.ico || '') + '</span>' +
                '<span data-i18n="' + sp.i18n + '">' + sp.fb + '</span>' +
                '</a>';
            }
            linkHtml += '</div>';
          }
        }
      } else {
        // 兜底：SCENES 拿不到（topnav 未加载）⇒ 仍拷贝 .links 的所有 a
        var links = linksEl.querySelectorAll('a');
        for (var i3 = 0; i3 < links.length; i3++) {
          var a3 = links[i3];
          linkHtml += '<a href="' + a3.getAttribute('href') + '" class="' + a3.className + '">' + a3.textContent + '</a>';
        }
      }

      drawer.innerHTML =
        '<div class="pm-drawer-title">' + brandText + '</div>' +
        '<nav class="pm-drawer-links">' + linkHtml + '</nav>' +
        '<div class="pm-drawer-hint">⌘K / Ctrl+K 全局搜索</div>';
      document.body.appendChild(drawer);

      // ⚠ 抽屉里的标签带 data-i18n ⇒ 需要 i18n.apply() 走一遍（否则切到
      //   en-US / zh-TW 时抽屉仍是中文兜底文案）。
      //   i18n.js 可能还没 ready ⇒ 没 ready 就等 i18n:change 事件再重建。
      try {
        if (window.I18n && typeof window.I18n.apply === 'function') {
          window.I18n.apply();
        } else {
          document.addEventListener('i18n:change', function () { build(); });
        }
      } catch (e) { /* 忽略：抽屉退回兜底文案 */ }

      // 点击抽屉里的链接：埋点 + 关闭（跳转是浏览器默认行为）
      var drawerLinks = drawer.querySelectorAll('a');
      for (var k = 0; k < drawerLinks.length; k++) {
        drawerLinks[k].addEventListener('click', function (e) {
          if (window.TL) {
            window.TL.track('nav_drawer_select', {
              href: this.getAttribute('href') || '',
              label: (this.textContent || '').slice(0, 30)
            });
          }
          close();
        });
      }
    }

    // 3. Esc 关闭
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && document.body.classList.contains('pm-drawer-open')) close();
    });
  }

  // 暴露 API（供命令面板 / 测试调用）
  var ND = { open: open, close: close, toggle: toggle, build: build };
  window.PM_NavDrawer = ND;

  function init() {
    injectStyle();
    build();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
