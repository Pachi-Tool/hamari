/* パチスロ レア小役カウンター（機種切替つき・1ページ版） */
(function () {
  var root = document.querySelector('.counter');
  if (!root) return;

  var DATA = window.SLOT_MACHINES || [];
  var gamesInput = document.getElementById('games');
  var select = document.getElementById('machine-select');
  var titleEl = document.getElementById('machine-title');
  var tagsEl = document.getElementById('machine-tags');
  var noteEl = document.getElementById('machine-note');
  var rolesEl = root.querySelector('.roles');
  var refEl = document.getElementById('ref-area');
  var totalsEl = document.getElementById('totals');
  var resetBtn = document.getElementById('reset');
  var shareBtn = document.getElementById('share');

  var machine = null;
  var state = { games: 0, counts: {} };

  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  function bySlug(slug) {
    for (var i = 0; i < DATA.length; i++) if (DATA[i].slug === slug) return DATA[i];
    return null;
  }
  function storeKey() { return 'slot-counter:' + machine.slug; }

  /* ---------- 保存・復元 ---------- */
  function save() {
    try { localStorage.setItem(storeKey(), JSON.stringify(state)); } catch (e) {}
  }
  function load() {
    state = { games: 0, counts: {} };
    machine.roles.forEach(function (r) { state.counts[r.name] = 0; });
    try {
      var raw = localStorage.getItem(storeKey());
      if (!raw) return;
      var d = JSON.parse(raw);
      if (typeof d.games === 'number' && isFinite(d.games)) state.games = Math.max(0, Math.round(d.games));
      if (d.counts) {
        Object.keys(state.counts).forEach(function (k) {
          var v = d.counts[k];
          if (typeof v === 'number' && isFinite(v)) state.counts[k] = Math.max(0, Math.round(v));
        });
      }
    } catch (e) {}
  }

  /* ---------- 計算 ---------- */
  function probText(count) {
    if (!count || !state.games) return '1/－';
    var d = state.games / count;
    return '1/' + (d >= 1000 ? Math.round(d) : d.toFixed(1));
  }
  function groupOf(r) { return r.group || 'rare'; }
  function rolesIn(g) {
    return machine.roles.filter(function (r) { return groupOf(r) === g; });
  }
  function groupCount(g) {
    return rolesIn(g).reduce(function (s, r) { return s + (state.counts[r.name] || 0); }, 0);
  }

  /* ---------- 描画：カード ---------- */
  /* 公表されている出現確率（1/○○ または 設定1〜6の範囲） */
  function theory(item) {
    if (!item) return null;
    if (item.common) return { val: '1/' + esc(item.common), label: '解析' };
    var probs = item.probs || {};
    var keys = Object.keys(probs).sort();
    if (keys.length === 1) return { val: '1/' + esc(probs[keys[0]]), label: '設定' + esc(keys[0]) };
    if (keys.length > 1) {
      return {
        val: '1/' + esc(probs[keys[0]]) + '〜1/' + esc(probs[keys[keys.length - 1]]),
        label: '設定' + esc(keys[0]) + '〜' + esc(keys[keys.length - 1])
      };
    }
    return { val: '－', label: '解析' };
  }

  function theoryCap(t) {
    return (t.label === '解析' ? '解析値' : '解析値（' + t.label + '）') + '：' + t.val;
  }

  function buildTotals() {
    if (!totalsEl) return;
    var h = '';
    if (rolesIn('rare').length) {
      var ct = machine.combined ? theory(machine.combined) : null;
      h += '<div class="label" style="margin-top:18px">レア小役合算</div>' +
        '<div class="total" data-group="rare">' +
        '<div class="t-label">レア小役合算</div>' +
        '<div class="t-box"><div class="t-count">0</div><div class="t-cap">回</div></div>' +
        '<div class="t-box"><div class="t-prob">1/－</div><div class="t-cap">現在の確率</div></div></div>' +
        (ct ? '<div class="total-theory">' + theoryCap(ct) + '</div>' : '');
    }
    if (rolesIn('bonus').length) {
      var bt = machine.bonus_combined ? theory(machine.bonus_combined) : null;
      h += '<div class="label" style="margin-top:18px">ボーナス合算</div>' +
        '<div class="total bonus" data-group="bonus">' +
        '<div class="t-label">ボーナス合算</div>' +
        '<div class="t-box"><div class="b-count">0</div><div class="t-cap">回</div></div>' +
        '<div class="t-box"><div class="b-prob">1/－</div><div class="t-cap">現在の確率</div></div></div>' +
        (bt ? '<div class="total-theory">' + theoryCap(bt) + '</div>' : '');
    }
    totalsEl.innerHTML = h;
  }

  function buildCards() {
    var h = '';
    machine.roles.forEach(function (r) {
      var n = esc(r.name);
      var t = theory(r);
      h += '<li class="role" data-role="' + n + '">' +
        '<div class="role-name">' + n + '</div>' +
        (r.alias ? '<div class="role-alias">＝' + esc(r.alias) + '</div>' : '') +
        '<button type="button" class="arrow up" aria-label="' + n + ' を1回足す">▲</button>' +
        '<div class="count">0</div>' +
        '<button type="button" class="arrow down" aria-label="' + n + ' を1回減らす">▼</button>' +
        '<div class="probs">' +
        '<div class="prob-row"><span class="k">' + t.label + '</span><span class="v theory">' + t.val + '</span></div>' +
        '<div class="prob-row"><span class="k">現在</span><span class="v now">1/－</span></div>' +
        '</div></li>';
    });
    rolesEl.innerHTML = h;
  }

  /* ---------- 描画：設定差の表 ---------- */
  function buildRef() {
    if (!refEl) return;
    var diffRoles = machine.roles.filter(function (r) { return r.diff && r.probs; });
    var noun = machine.type === 'Aタイプ' ? '小役' : 'レア小役';
    var headEl = document.getElementById('ref-heading');
    if (headEl) headEl.textContent = (diffRoles.length ? '設定推測に使える' : '') + noun + (diffRoles.length ? '' : 'の出現率');
    var h = '';
    if (!diffRoles.length) {
      h += '<p class="note">この機種は、' + noun + 'の出現率に設定差が確認されていません。' +
        'カウントは実戦データの記録用としてお使いください。</p>';
    } else {
      var settings = [];
      diffRoles.forEach(function (r) {
        Object.keys(r.probs).forEach(function (k) { if (settings.indexOf(k) < 0) settings.push(k); });
      });
      settings.sort();
      h += '<div class="tablewrap"><table class="ref"><tr><th>' + noun + '</th>';
      settings.forEach(function (s) { h += '<th>設定' + esc(s) + '</th>'; });
      h += '</tr>';
      diffRoles.forEach(function (r) {
        h += '<tr><td class="rolecell hit">' + esc(r.name) + '</td>';
        settings.forEach(function (s) {
          h += '<td>' + (r.probs[s] ? '1/' + esc(r.probs[s]) : '－') + '</td>';
        });
        h += '</tr>';
      });
      h += '</table></div><p class="note">設定差が確認されているのはこの' + noun + 'です。' +
        'ここが伸びているかどうかが設定推測の手がかりになります。</p>';
    }

    var others = machine.roles.filter(function (r) { return !(r.diff && r.probs); });
    if (others.length) {
      h += '<h3 class="sub-h">そのほかの' + noun + '</h3>' +
        '<div class="tablewrap"><table class="ref"><tr><th>' + noun + '</th><th>出現率</th></tr>';
      others.forEach(function (r) {
        var v;
        if (r.common) v = '1/' + esc(r.common) + '<span class="cap">全設定共通</span>';
        else if (r.probs && Object.keys(r.probs).length) {
          var k0 = Object.keys(r.probs).sort()[0];
          v = '1/' + esc(r.probs[k0]) + '<span class="cap">設定' + esc(k0) + 'の値</span>';
        }
        else v = '<span class="cap">調査中</span>';
        h += '<tr><td class="rolecell">' + esc(r.name) + '</td><td>' + v + '</td></tr>';
      });
      h += '</table></div>';
    }

    if (machine.sources && machine.sources.length) {
      h += '<p class="note src">確率の出典：' + machine.sources.map(function (u) {
        return '<a href="' + esc(u) + '" target="_blank" rel="nofollow noopener">' +
          esc(u.split('/')[2]) + '</a>';
      }).join('、') + '</p>';
    }
    refEl.innerHTML = h;
  }

  /* ---------- 描画：数値 ---------- */
  function renderCounts() {
    if (document.activeElement !== gamesInput) gamesInput.value = state.games;
    Array.prototype.forEach.call(rolesEl.querySelectorAll('.role'), function (el) {
      var key = el.dataset.role;
      el.querySelector('.count').textContent = state.counts[key] || 0;
      el.querySelector('.v.now').textContent = probText(state.counts[key] || 0);
    });
    var rc = document.querySelector('.t-count');
    if (rc) {
      var t = groupCount('rare');
      rc.textContent = t;
      document.querySelector('.t-prob').textContent = probText(t);
    }
    var bc = document.querySelector('.b-count');
    if (bc) {
      var bn = groupCount('bonus');
      bc.textContent = bn;
      document.querySelector('.b-prob').textContent = probText(bn);
    }
    disarmReset();
  }

  /* ---------- 機種の切替 ---------- */
  function applyMachine(m, pushUrl) {
    machine = m;
    root.dataset.slug = m.slug;
    root.dataset.name = m.name;
    var title = m.name + ' ' + (m.suffix || 'レア小役合算・レア小役カウンター');
    if (titleEl) titleEl.textContent = title;
    if (noteEl) noteEl.textContent = m.note || '';
    if (tagsEl) {
      tagsEl.innerHTML = [m.maker, m.type, m.intro].filter(Boolean)
        .map(function (c) { return '<span class="tag">' + esc(c) + '</span>'; }).join('');
    }
    if (select) select.value = m.slug;
    buildCards();
    buildTotals();
    buildRef();
    var cardHead = document.getElementById('count-label');
    if (cardHead) cardHead.textContent =
      (m.type === 'Aタイプ' ? '小役' : 'レア小役') + 'カウント（▲で＋1／▼で−1）';
    load();
    renderCounts();
    // 選んだ機種を覚えておく（次に開いたとき、同じ機種から始める）
    try { localStorage.setItem('slot-counter:last', m.slug); } catch (e) {}
    // アドレスに機種を入れる（Xに投稿したリンクから同じ機種が開くように）
    if (pushUrl && window.history && history.replaceState) {
      try { history.replaceState({ slug: m.slug }, '', '?m=' + encodeURIComponent(m.slug)); } catch (e) {}
    }
  }

  if (select) {
    select.addEventListener('change', function () {
      var m = bySlug(select.value);
      if (m) { applyMachine(m, true); window.scrollTo({ top: 0, behavior: 'smooth' }); }
    });
  }

  /* ---------- 操作 ---------- */
  root.addEventListener('click', function (ev) {
    var btn = ev.target.closest('.arrow');
    if (!btn) return;
    var key = btn.closest('.role').dataset.role;
    state.counts[key] = Math.max(0, (state.counts[key] || 0) + (btn.classList.contains('up') ? 1 : -1));
    save(); renderCounts();
  });

  Array.prototype.forEach.call(document.querySelectorAll('.step'), function (btn) {
    btn.addEventListener('click', function () {
      state.games = Math.max(0, state.games + (parseInt(btn.dataset.step, 10) || 0));
      save(); renderCounts();
    });
  });

  gamesInput.addEventListener('input', function () {
    var v = parseInt(gamesInput.value, 10);
    state.games = isFinite(v) && v > 0 ? v : 0;
    save(); renderCounts();
  });

  /* ---------- リセット（2回押しで確定） ---------- */
  var armTimer = null;
  function disarmReset() {
    if (!resetBtn) return;
    resetBtn.dataset.armed = '0';
    resetBtn.textContent = 'リセット';
    if (armTimer) { clearTimeout(armTimer); armTimer = null; }
  }
  if (resetBtn) {
    resetBtn.addEventListener('click', function () {
      if (resetBtn.dataset.armed === '1') {
        state.games = 0;
        Object.keys(state.counts).forEach(function (k) { state.counts[k] = 0; });
        save(); renderCounts();
        return;
      }
      resetBtn.dataset.armed = '1';
      resetBtn.textContent = 'もう一度押すと消去';
      armTimer = setTimeout(disarmReset, 4000);
    });
  }

  /* ---------- Xに投稿 ---------- */
  if (shareBtn) {
    shareBtn.addEventListener('click', function () {
      var lines = [machine.name + ' レア小役カウンター', '総ゲーム数 ' + state.games + 'G'];
      machine.roles.forEach(function (r) {
        lines.push(r.name + ' ' + (state.counts[r.name] || 0) + '回 (' + probText(state.counts[r.name] || 0) + ')');
      });
      if (rolesIn('rare').length) {
        var t = groupCount('rare');
        lines.push('レア小役合算 ' + t + '回 (' + probText(t) + ')');
      }
      if (rolesIn('bonus').length) {
        var bn = groupCount('bonus');
        lines.push('ボーナス合算 ' + bn + '回 (' + probText(bn) + ')');
      }
      window.open('https://twitter.com/intent/tweet?text=' +
        encodeURIComponent(lines.join('\n') + '\n') +
        '&url=' + encodeURIComponent(location.href) +
        '&hashtags=' + encodeURIComponent('パチスロ,レア小役カウンター'), '_blank', 'noopener');
    });
  }

  /* ---------- 起動 ---------- */
  var fromUrl = null, last = null;
  try { fromUrl = new URLSearchParams(location.search).get('m'); } catch (e) {}
  try { last = localStorage.getItem('slot-counter:last'); } catch (e) {}
  var initial = bySlug(fromUrl) || bySlug(last) || bySlug(root.dataset.slug) || DATA[0];
  if (initial) applyMachine(initial, false);
})();
