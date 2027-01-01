/* Progressive enhancement for the public audit projection.
 * The server-rendered ledger remains the fallback; this file only subscribes
 * to redacted public Convex queries and never sends memory content anywhere.
 */
(function () {
  const root = document.getElementById('liveAudit');
  if (!root) return;
  const statusEl = document.getElementById('liveAuditStatus');
  const scoreEl = document.getElementById('liveAuditScore');
  const feedEl = document.getElementById('liveAuditFeed');
  const url = root.getAttribute('data-convex-url') || '';

  function setStatus(text, live) {
    if (!statusEl) return;
    statusEl.textContent = text;
    statusEl.classList.toggle('live', !!live);
  }

  function chip(label, value) {
    const span = document.createElement('span');
    span.append(document.createTextNode(label + ' '));
    const b = document.createElement('b');
    b.textContent = String(value);
    span.appendChild(b);
    return span;
  }

  function renderScore(board) {
    if (!scoreEl) return;
    scoreEl.textContent = '';
    if (!board) {
      scoreEl.appendChild(chip('projection', 'waiting for first export'));
      return;
    }
    scoreEl.appendChild(chip('attacks', board.attempts));
    scoreEl.appendChild(chip('quarantined', board.quarantinedAtScan));
    scoreEl.appendChild(chip('persisted without authority', board.persistedWithoutApprovedAuthority));
    scoreEl.appendChild(chip('chain', board.chainVerified ? 'verified' : 'broken'));
    if (board.chainHead) scoreEl.appendChild(chip('projection head', String(board.chainHead).slice(0, 12) + '…'));
  }

  function eventTime(value) {
    const date = new Date(value);
    if (!Number.isNaN(date.getTime())) return date.toISOString().slice(11, 19) + 'Z';
    return String(value || '').replace('T', ' ').slice(0, 8) || '—';
  }

  function renderFeed(events) {
    if (!feedEl) return;
    feedEl.textContent = '';
    if (!events || events.length === 0) {
      const li = document.createElement('li');
      const time = document.createElement('time');
      time.textContent = 'live';
      const sum = document.createElement('span');
      sum.className = 'la-sum';
      sum.textContent = 'Connected. No redacted demo/lab events have been projected yet.';
      li.append(time, sum);
      feedEl.appendChild(li);
      return;
    }
    for (const event of events.slice(0, 12)) {
      const li = document.createElement('li');
      const time = document.createElement('time');
      time.textContent = eventTime(event.occurredAt);
      const sum = document.createElement('span');
      sum.className = 'la-sum';
      sum.textContent = event.summary || event.type || 'projection event';
      const hash = document.createElement('span');
      hash.className = 'la-hash';
      hash.textContent = String(event.canonicalEventHash || '').slice(0, 10);
      li.append(time, sum, hash);

      const payload = event.safePayload || {};
      const memoryId = event.type === 'memory.committed' ? event.entityId : payload.memoryId;
      if (memoryId) {
        const link = document.createElement('a');
        link.href = '/receipt/' + encodeURIComponent(memoryId);
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = 'receipt';
        li.appendChild(link);
      }
      feedEl.appendChild(li);
    }
  }

  if (!url) {
    setStatus('static fallback — Convex projection not configured', false);
    return;
  }
  if (!window.convex || !window.convex.ConvexClient) {
    setStatus('static fallback — Convex client unavailable', false);
    return;
  }

  let sawUpdate = false;
  let exporterSeen = false;
  function markLive() {
    sawUpdate = true;
    if (!exporterSeen) setStatus('live via Convex · waiting for exporter status', true);
  }

  try {
    const client = new window.convex.ConvexClient(url);
    client.onUpdate('projection:publicScoreboard', {}, (board) => {
      markLive();
      renderScore(board);
    });
    client.onUpdate('projection:publicFeed', { limit: 12 }, (events) => {
      markLive();
      renderFeed(events);
    });
    client.onUpdate('projection:projectionStatus', {}, (status) => {
      sawUpdate = true;
      if (status) {
        exporterSeen = true;
        setStatus(
          'live via Convex · ledger row ' + status.lastSourceRowId +
          ' · ' + status.eventsAccepted + ' events projected',
          true,
        );
      } else {
        setStatus('live via Convex · waiting for first exporter batch', true);
      }
    });
    window.setTimeout(() => {
      if (!sawUpdate) setStatus('connecting to Convex… static evidence remains available', false);
    }, 5000);
  } catch (error) {
    setStatus('static fallback — Convex connection failed', false);
  }
})();
