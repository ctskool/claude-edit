// This optional companion observes the normal player poll. It never submits a
// decision, changes a review setting, or navigates away from the review.
(() => {
  'use strict';
  const button = document.getElementById('edit-replay');
  const theater = document.getElementById('edit-theater');
  const video = document.getElementById('v');
  const query = new URLSearchParams(location.search);
  const allowAuto = !['noshow','show','capture','replay'].some(k => query.has(k));
  let requested = query.has('replay') && !query.has('capture');
  let prior = null, last = null, item = null, frame = null, watchdog = 0;
  let busy = () => true;
  const once = new Set();

  function remembered(tag) {
    try { return once.has(tag) || localStorage.getItem(tag) === '1'; }
    catch { return once.has(tag); }
  }
  function remember(tag) {
    once.add(tag);
    try { localStorage.setItem(tag, '1'); } catch {}
  }
  function close() {
    clearTimeout(watchdog);
    if (!frame) return;
    frame.remove();
    frame = null;
    if (theater.open) theater.close();
    if (!button.hidden) button.focus({preventScroll:true});
  }
  function expire() {
    item?.controller?.abort();
    item = null;
    button.hidden = true;
    close();
  }

  function label(t) {
    if (t !== item) return;
    const loading = t.intent && !t.error && t.phase !== 'ready';
    button.hidden = !t.key;
    button.setAttribute('aria-busy', String(Boolean(loading)));
    button.textContent = t.error ? 'Retry replay' : loading ? 'Preparing replay…' :
      t.intent ? 'Replay queued' : 'Edit Replay';
    button.title = t.error ? 'Replay unavailable. Retry without changing your edit.' :
      t.intent ? 'Click to cancel opening the replay' :
      'Open the approved edit on an empty timeline (Shift+R)';
  }
  function failed(t) {
    if (t !== item) return;
    t.error = true;
    t.intent = null;
    close();
    label(t);
  }
  function occupied(t) {
    if (busy() || document.hidden || !document.hasFocus() || document.fullscreenElement ||
        document.querySelector('dialog[open]:not(#edit-theater), #spectacle') ||
        document.activeElement?.closest('input,textarea,select,[contenteditable=true]')) return true;
    return t.intent === 'auto' && !video.paused;
  }
  function open(t) {
    if (t !== item || !t.intent || frame || occupied(t)) return;
    const automatic = t.intent === 'auto';
    if (automatic && (t.access !== 'current' || remembered(t.tag))) {
      t.intent = null;
      label(t);
      return;
    }
    t.intent = null;
    label(t);
    video.pause();
    frame = document.createElement('iframe');
    frame.title = 'Edit Replay';
    frame.allow = 'autoplay; fullscreen';
    frame.src = 'edit-replay/' + t.key + '/index.html';
    t.autoplay = automatic;
    theater.replaceChildren(frame);
    theater.showModal();
    frame.focus();
    watchdog = setTimeout(() => failed(t), 35000);
  }
  window.addEventListener('message', e => {
    if (!frame || !item || e.origin !== location.origin || e.source !== frame.contentWindow ||
        e.data?.type !== 'edit-replay') return;
    if (e.data.event === 'close') close();
    if (e.data.event === 'error') failed(item);
    if (e.data.event === 'ready') {
      clearTimeout(watchdog);
      remember(item.tag);
      frame.focus();
      if (item.autoplay && !document.hidden && document.hasFocus()) {
        frame.contentWindow.postMessage({type:'edit-replay',event:'start'},location.origin);
      }
      item.autoplay = false;
    }
  });
  theater.addEventListener('cancel', e => { e.preventDefault(); close(); });
  video.addEventListener('play', () => { if (frame) video.pause(); });

  // Every received key is specific to this review session and delivery.
  // Forget an old request as soon as a picture or finishing decision changes.
  async function check(t, retry = false) {
    if (t !== item || t.reading) return;
    t.reading = true;
    try {
      if (retry) t.error = false;
      const prepare = Boolean(t.intent);
      const params = prepare ? '?prepare=1' + (retry ? '&retry=1' : '') : '';
      t.controller = new AbortController();
      const r = await fetch('edit-replay/status/' + t.sha + params,
                            {cache:'no-store', signal:t.controller.signal});
      if (t !== item) return;
      if (!r.ok) throw Error('Unavailable');
      const result = await r.json();
      if (t !== item) return;
      if (result.phase === 'unavailable' || (t.output && result.sha && t.output !== result.sha)) {
        if (t.key) { close(); t.intent = null; }
        t.phase = 'unavailable';
        t.key = null;
        label(t);
        return;
      }
      if (t.key && t.key !== result.key) {
        close();
        t.intent = null;
      }
      // Long-form delivery has its own receipt and can finish after approval.
      if (t.phase === 'unavailable' && !t.output && allowAuto && !t.intent)
        t.intent = 'auto';
      t.key = result.key;
      t.phase = result.phase;
      t.access = result.access;
      t.tag = t.prefix + result.key;
      if (t.intent === 'auto' && remembered(t.tag)) t.intent = null;
      if (t.phase === 'error') return failed(t);
      if (t.phase === 'available') t.error = false;
      label(t);
      if (t.phase === 'ready') open(t);
      if (!prepare && t.intent && t.phase === 'available') queueMicrotask(() => check(t));
    } catch (error) {
      if (t === item && t.key && error.name !== 'AbortError' && (retry || t.intent || frame)) failed(t);
    } finally { t.reading = false; }
  }
  function toggle() {
    const t = item;
    if (!t || button.hidden || frame) return;
    if (t.intent) { t.intent = null; label(t); return; }
    t.intent = 'manual';
    label(t);
    check(t, t.error);
  }
  button.addEventListener('click', toggle);
  document.addEventListener('keydown', e => {
    if (!e.shiftKey || e.ctrlKey || e.altKey || e.metaKey || e.repeat ||
        e.key.toLowerCase() !== 'r' || button.hidden ||
        e.target.closest?.('input,textarea,select,[contenteditable=true]') ||
        document.querySelector('dialog[open], #spectacle')) return;
    e.preventDefault();
    toggle();
  }, true);

  function sync(state, loaded, isBusy) {
    busy = isBusy;
    const a = state?.approval, pic = state?.picture, sha = pic?.file_sha256;
    const long = a?.kind === 'longform', final = a?.final;
    const finished = a?.state === 'approved' && !a.next && (long ?
      a.record?.scope === 'full' : final?.stage === 'done' && final.schema === 3 && final.output?.sha256);
    const revision = sha && [sha,pic.composition_rev,pic.lock_revision].join('.');
    const id = finished && revision && [revision, a.record?.created, long ? 'full' : final.output.sha256].join('.');
    const transition = revision && prior === revision && last !== id;
    prior = revision;
    last = id;
    if (!id || loaded !== sha || state.notes?.some(n => !n.closed && !n.older_picture)) {
      if (item) expire();
      return;
    }
    if (item?.id !== id) {
      expire();
      item = {id, sha, output:long ? null : final.output.sha256, phase:'initial',
              prefix:'edit-replay-seen:' + state.review_workspace + ':' + state.project + ':',
              intent: requested ? 'manual' : transition && allowAuto ? 'auto' : null};
      requested = false;
    }
    check(item);
  }
  window.EditReplay = {sync, expire};
})();
