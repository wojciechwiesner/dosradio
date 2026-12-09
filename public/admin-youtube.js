/* AmbiRadio admin: "YouTube Live" tab.
 * Restream start/stop per channel, live status, chat moderation queue (approve / reject / ban).
 * Keys are never shown: the API only answers "set" / "missing".
 * Loaded by admin.html before its inline script; registered as window.AmbiYouTubeTab(view, helpers).
 */
(function () {
  'use strict';
  var BASE = '/admin/youtube';
  var REFRESH_MS = 5000;
  var QUEUE_LIMIT = 50;
  var STATUS_TABS = [
    { id: 'review', t: 'Do akceptacji' },
    { id: 'yt_blocked', t: 'Zablokowane przez filtr' },
    { id: 'pending', t: 'Zaakceptowane' },
    { id: 'aired', t: 'Na antenie' },
    { id: 'rejected', t: 'Odrzucone' }
  ];
  var REASONS = {
    link: 'link / kontakt', abuse: 'wulgaryzmy', spam: 'spam', caps: 'krzyk (CAPS)', repeat: 'powtórzenia',
    duplicate: 'duplikat', flood: 'flood', short: 'za krótkie', empty: 'puste', banned: 'zbanowany', llm: 'sędzia LLM'
  };
  var STATE_PILL = { live: 'ok', starting: 'ac', restarting: 'off', stopped: '', finished: '', polling: 'ok', off: '' };

  function render(v, h) {
    var esc = h.esc, api = h.api, toast = h.toast, fdate = h.fdate;
    var state = { status: 'review', station: '', data: null, stations: [] };
    var timer = null;

    function pill(text, cls) { return '<span class="pill ' + (cls || '') + '">' + esc(text) + '</span>'; }
    function flag(ok, yes, no) { return pill(ok ? yes : no, ok ? 'ok' : 'off'); }

    function credsCard(d) {
      var c = d.credentials, q = d.quota;
      var resetH = Math.round(q.resets_in_s / 360) / 10;
      return '<div class="card"><h2>Konfiguracja (wartości nigdy nie są pokazywane)</h2><div class="row">' +
        '<span>Klucz streamu (globalny): ' + flag(c.stream_key_global, 'ustawiony', 'brak') + '</span>' +
        '<span>API key: ' + flag(c.api_key, 'ustawiony', 'brak') + '</span>' +
        '<span>OAuth: ' + flag(c.oauth, 'ustawiony', 'brak') + '</span>' +
        '<span>Odpowiedzi na czacie: ' + flag(c.replies_enabled, 'włączone', 'wyłączone') + '</span></div>' +
        '<p class="muted" style="margin:10px 0 0">Limit API dziś: ' + h.fmt(q.used) + ' / ' + h.fmt(q.limit) +
        ' jednostek (zostało ' + h.fmt(q.remaining) + ', rezerwa na odpowiedzi ' + h.fmt(q.reserve) +
        '). Reset za ' + resetH + ' h (północ czasu pacyficznego).</p></div>';
    }

    function channelRow(ch) {
      var r = ch.restream || {}, chat = ch.chat || {};
      var live = r.live ? 'live' : (r.state || 'stopped');
      var chatInfo = chat.state === 'off' ? '' : ' · odebrane ' + (chat.received || 0) + ', w kolejce ' +
        (chat.queued || 0) + ', zablok. ' + (chat.blocked || 0) + (chat.next_poll_s ? ', kolejne pobranie za ' + chat.next_poll_s + ' s' : '');
      var err = chat.last_error ? '<div class="muted" style="color:var(--bad)">Czat: ' + esc(chat.last_error) + '</div>' : '';
      var log = (r.log || []).length ? '<details><summary class="muted">Log ffmpeg</summary><pre style="white-space:pre-wrap;font-size:12px">' +
        esc(r.log.join('\n')) + '</pre></details>' : '';
      var running = r.state && r.state !== 'stopped' && r.state !== 'finished';
      return '<tr data-sid="' + esc(ch.station_id) + '"><td><b>' + esc(ch.name) + '</b><div class="muted">' + esc(ch.station_id) + '</div></td>' +
        '<td>' + pill(ch.key === 'set' ? 'klucz: ' + ch.key_source : 'klucz: brak', ch.key === 'set' ? 'ok' : 'off') + '</td>' +
        '<td>' + pill('stream: ' + live, STATE_PILL[live]) + (r.restarts ? ' ' + pill('restarty: ' + r.restarts, 'ac') : '') + '</td>' +
        '<td>' + pill('czat: ' + (chat.state || 'off'), STATE_PILL[chat.state]) + '<span class="muted">' + esc(chatInfo) + '</span>' + err + log + '</td>' +
        '<td class="row" style="justify-content:flex-end">' +
        (running ? '<button class="btn bad" data-act="stop">Zatrzymaj</button>'
          : '<button class="btn pri" data-act="start"' + (ch.key === 'set' ? '' : ' disabled title="Brak klucza streamu"') + '>Start</button>') +
        (chat.state === 'polling' || chat.state === 'starting' ? '<button class="btn" data-act="chat/stop">Czat stop</button>'
          : '<button class="btn" data-act="chat/start"' + (ch.chat_possible ? '' : ' disabled title="Brak API key + video id albo OAuth"') + '>Czat start</button>') +
        '<button class="btn" data-act="frame">Podgląd kadru</button></td></tr>';
    }

    function channelsCard(d) {
      var opts = state.stations.map(function (s) {
        return '<option value="' + esc(s.id) + '">' + esc(s.name || s.id) + '</option>';
      }).join('');
      var rows = d.channels.length ? d.channels.map(channelRow).join('')
        : '<tr><td colspan="5" class="muted">Brak skonfigurowanych kanałów. Ustaw YOUTUBE_CHANNELS albo YOUTUBE_STREAM_KEY_&lt;STACJA&gt; albo wybierz stację poniżej.</td></tr>';
      return '<div class="card"><h2>Kanały</h2><div class="scroll"><table><thead><tr><th>Stacja</th><th>Klucz</th><th>Stream</th><th>Czat</th><th></th></tr></thead>' +
        '<tbody id="ytCh">' + rows + '</tbody></table></div>' +
        '<div class="row" style="margin-top:12px"><label>Pokaż stację<select id="ytAdd"><option value="">wybierz</option>' + opts + '</select></label></div>' +
        '<div id="ytFrame" style="margin-top:12px"></div></div>';
    }

    function queueItem(c) {
      var reason = c.reason ? ' ' + pill(REASONS[c.reason] || c.reason, 'off') : '';
      var reviewable = c.status === 'review' || c.status === 'yt_blocked';
      return '<tr data-id="' + esc(c.id) + '"><td class="muted">' + fdate(c.created_at) + '</td><td>' + esc(c.station_id) + '</td>' +
        '<td><b>' + esc(c.nick) + '</b><div class="muted" style="font-size:12px">' + esc(c.author_channel_id) + '</div></td>' +
        '<td>' + esc(c.text) + reason + '</td><td>' + h.fmt(c.score) + '</td>' +
        '<td class="row" style="justify-content:flex-end">' +
        (reviewable ? '<button class="btn ok" data-q="approve">Akceptuj</button><button class="btn" data-q="reject">Odrzuć</button>' : '') +
        '<button class="btn bad" data-q="ban">Ban autora</button></td></tr>';
    }

    function queueCard(items, bans) {
      var seg = STATUS_TABS.map(function (s) {
        return '<button type="button" data-st="' + s.id + '" class="' + (s.id === state.status ? 'on' : '') + '">' + esc(s.t) + '</button>';
      }).join('');
      var rows = items.length ? items.map(queueItem).join('') : '<tr><td colspan="6" class="muted">Pusto.</td></tr>';
      var banRows = bans.map(function (b) {
        return '<tr><td>' + esc(b.author_name || '') + '</td><td class="muted">' + esc(b.author_channel_id) + '</td><td>' + esc(b.reason || '') +
          '</td><td class="muted">' + fdate(b.created_at) + '</td><td><button class="btn" data-unban="' + esc(b.author_channel_id) + '">Odbanuj</button></td></tr>';
      }).join('');
      return '<div class="card"><h2>Moderacja czatu</h2><p class="muted" style="margin:0">Kolejność: filtr deterministyczny, sędzia LLM, decyzja admina. ' +
        'Na antenę i na ekran trafiają tylko zaakceptowane wiadomości.</p><div class="seg" id="ytSeg">' + seg + '</div>' +
        '<div class="scroll"><table><thead><tr><th>Czas</th><th>Stacja</th><th>Autor</th><th>Treść</th><th>Wynik</th><th></th></tr></thead>' +
        '<tbody id="ytQ">' + rows + '</tbody></table></div></div>' +
        (bans.length ? '<div class="card"><h2>Zbanowani autorzy</h2><div class="scroll"><table><tbody id="ytBans">' + banRows + '</tbody></table></div></div>' : '');
    }

    function showFrame(sid) {
      fetch(h.API + BASE + '/channels/' + encodeURIComponent(sid) + '/frame.png', { headers: h.authHeaders({}), credentials: 'include' })
        .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
        .then(function (b) {
          var box = $('#ytFrame');
          if (box) box.innerHTML = '<img alt="Kadr streamu ' + esc(sid) + '" style="width:100%;max-width:640px;border:1px solid var(--bd);border-radius:8px" src="' + URL.createObjectURL(b) + '">';
        }).catch(function (e) { toast('Podgląd: ' + e.message, true); });
    }

    function $(s) { return v.querySelector(s); }

    function act(path, body, okMsg) {
      return api(BASE + path, { method: 'POST', body: body || {} }).then(function (r) { toast(okMsg); return r; })
        .catch(function (e) { toast(e.message, true); }).then(load);
    }

    function wire() {
      v.querySelectorAll('#ytCh [data-act]').forEach(function (b) {
        var sid = b.closest('tr').dataset.sid, a = b.dataset.act;
        b.onclick = function () {
          if (a === 'frame') return showFrame(sid);
          b.disabled = true;
          act('/channels/' + encodeURIComponent(sid) + '/' + a, a === 'start' ? { chat: true } : {}, 'OK: ' + a + ' ' + sid);
        };
      });
      v.querySelectorAll('#ytQ [data-q]').forEach(function (b) {
        var tr = b.closest('tr'), id = tr.dataset.id, q = b.dataset.q;
        b.onclick = function () {
          var body = q === 'ban' ? { reason: 'admin' } : {};
          act('/comments/' + encodeURIComponent(id) + '/' + q, body, q === 'ban' ? 'Autor zbanowany' : 'Zapisano');
        };
      });
      v.querySelectorAll('#ytSeg [data-st]').forEach(function (b) {
        b.onclick = function () { state.status = b.dataset.st; load(); };
      });
      v.querySelectorAll('[data-unban]').forEach(function (b) {
        b.onclick = function () {
          api(BASE + '/bans/' + encodeURIComponent(b.dataset.unban), { method: 'DELETE' })
            .then(function () { toast('Odbanowano'); }).catch(function (e) { toast(e.message, true); }).then(load);
        };
      });
      var add = $('#ytAdd');
      if (add) add.onchange = function () { state.station = add.value; load(); };
    }

    function load() {
      if (!v.isConnected || location.hash !== '#youtube') { clearInterval(timer); return Promise.resolve(); }
      var qs = state.station ? '?station_id=' + encodeURIComponent(state.station) : '';
      return Promise.all([
        api(BASE + '/status' + qs),
        api(BASE + '/queue?status=' + state.status + '&limit=' + QUEUE_LIMIT)
      ]).then(function (res) {
        var frame = $('#ytFrame') ? $('#ytFrame').innerHTML : '';
        v.innerHTML = h.head('YouTube Live', 'Restream stacji na YouTube (RTMPS) i moderowany czat na żywo.') +
          credsCard(res[0]) + channelsCard(res[0]) + queueCard(res[1].items || [], res[1].bans || []);
        if (frame) $('#ytFrame').innerHTML = frame;
        if (state.station) $('#ytAdd').value = state.station;
        wire();
      });
    }

    return api('/admin/catalog').then(function (c) {
      state.stations = (c.stations || []).map(function (s) { return { id: s.id, name: s.name }; });
    }).catch(function () { state.stations = []; }).then(function () {
      timer = setInterval(load, REFRESH_MS);
      return load();
    });
  }

  window.AmbiYouTubeTab = render;
})();
