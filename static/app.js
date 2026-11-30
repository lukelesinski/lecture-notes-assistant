'use strict';
const $ = id => document.getElementById(id);
let selectedFile, sourceUrl, recapUrl, result, recorder, micStream, timer, elapsed = 0;
let busy = false, recording = false;

function setControls() {
  $('audio-file').disabled = busy || recording;
  $('submit').disabled = busy || recording || !selectedFile;
  $('record').disabled = busy || recording;
  $('stop').disabled = !recording;
}
function clearError() { $('error').hidden = true; }
function error(message) { $('error').textContent = message; $('error').hidden = false; }
function choose(file) {
  clearError();
  if (!file) return;
  if (file.size > 25 * 1024 * 1024) return error('Choose a recording smaller than 25 MB.');
  if (sourceUrl) URL.revokeObjectURL(sourceUrl);
  selectedFile = file;
  sourceUrl = URL.createObjectURL(file);
  $('source-audio').src = sourceUrl;
  $('source-audio').hidden = false;
  $('file-label').textContent = file.name;
  $('status').textContent = 'Ready. Use an English recording of 90 seconds or less.';
  $('results').hidden = true;
  result = undefined;
  setControls();
}
$('audio-file').addEventListener('change', event => choose(event.target.files[0]));

function stopMic() {
  if (recorder && recorder.state !== 'inactive') recorder.stop();
}
$('record').addEventListener('click', async () => {
  clearError();
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    return error('Recording is unavailable in this browser. Upload a file instead. Microphone access requires HTTPS or localhost.');
  }
  busy = true; setControls();
  try {
    micStream = await navigator.mediaDevices.getUserMedia({audio:true});
    const mime = ['audio/webm;codecs=opus','audio/mp4','audio/ogg;codecs=opus'].find(type => MediaRecorder.isTypeSupported(type));
    recorder = new MediaRecorder(micStream, mime ? {mimeType:mime} : undefined);
    const chunks = [];
    recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
    recorder.onstop = () => {
      clearInterval(timer);
      micStream.getTracks().forEach(track => track.stop());
      recording = false;
      const type = recorder.mimeType || chunks[0]?.type || 'audio/webm';
      const extension = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : 'webm';
      choose(new File(chunks, `lecture-recording.${extension}`, {type}));
      $('record-time').textContent = '';
      setControls();
    };
    recorder.onerror = () => { stopMic(); error('Recording failed. Please upload an audio file instead.'); };
    recorder.start();
    recording = true; elapsed = 0;
    $('record-time').textContent = '0:00 / 1:30';
    timer = setInterval(() => {
      elapsed++;
      $('record-time').textContent = `${Math.floor(elapsed/60)}:${String(elapsed%60).padStart(2,'0')} / 1:30`;
      if (elapsed >= 89) stopMic();
    },1000);
    $('status').textContent = 'Recording. Stop when your lecture segment is complete.';
  } catch (_) {
    micStream?.getTracks().forEach(track => track.stop());
    error('Could not access the microphone. Allow microphone access or upload an audio file.');
  } finally { busy = false; setControls(); }
});
$('stop').addEventListener('click', stopMic);

function add(parent, tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  parent.appendChild(element);
  return element;
}
function render(data) {
  const transcription = data.transcription, analysis = data.analysis, guide = data.study_guide;
  const containers = ['metrics','notes','terms','entities','quiz','glossary','transcript'];
  containers.forEach(id => $(id).replaceChildren());
  [
    [transcription.duration_seconds.toFixed(1)+'s','Recording duration'],
    [transcription.confidence == null ? 'Unavailable' : Math.round(transcription.confidence*100)+'%','Recognition confidence'],
    [analysis.key_terms.length,'Distinct key phrases'],
    [data.metrics.key_terms_per_minute ?? 'Unavailable','Key terms per minute']
  ].forEach(([value,label]) => {const tile = add($('metrics'),'div','','metric');add(tile,'strong',value);add(tile,'span',label);});
  guide.notes.forEach(note => add($('notes'),'li',note));
  analysis.key_terms.forEach(term => add($('terms'),'span',term,'tag'));
  analysis.entities.forEach(entity => add($('entities'),'li',`${entity.text} · ${entity.category}`));
  if (!analysis.entities.length) add($('entities'),'li','No entities identified.');
  $('quiz-status').textContent = guide.quiz_status === 'ready' ? 'Reveal each answer after trying the question.' : 'The recording did not supply three distinct matching sentences. The available questions appear below.';
  guide.quiz.forEach((question,index) => {const detail = add($('quiz'),'details','');add(detail,'summary',`${index+1}. ${question.question}`);add(detail,'p','Answer: '+question.answer);add(detail,'p','Source: '+question.source_excerpt);});
  guide.glossary.forEach(entry => {const row = add($('glossary'),'div','','glossary-entry');add(row,'strong',entry.term);add(row,'p',entry.source_excerpt);});
  if (!guide.glossary.length) add($('glossary'),'p','No matching glossary excerpts were found.');
  if (transcription.segments.length) {
    transcription.segments.forEach(segment => {
      const row = add($('transcript'),'p','');
      const stamp = `${Math.floor(segment.offset/60)}:${String(Math.floor(segment.offset%60)).padStart(2,'0')}`;
      const button = add(row,'button',stamp); button.type = 'button';
      button.setAttribute('aria-label',`Play original recording from ${stamp}`);
      button.addEventListener('click', () => {
        $('source-audio').currentTime = segment.offset;
        $('source-audio').play().catch(() => error('This browser cannot play the original format. Read the transcript or download and play the original recording locally.'));
      });
      add(row,'span',segment.text);
    });
  } else add($('transcript'),'p',transcription.transcript);
  $('recap-text').textContent = data.spoken_summary.text;
  if (recapUrl) URL.revokeObjectURL(recapUrl);
  const bytes = Uint8Array.from(atob(data.spoken_summary.audio_base64), char => char.charCodeAt(0));
  recapUrl = URL.createObjectURL(new Blob([bytes], {type:data.spoken_summary.mime_type}));
  $('recap-audio').src = recapUrl;
  $('trace').textContent = data.trace_id ? 'Application Insights operation ID: '+data.trace_id : 'Azure telemetry is not configured. Add the connection string on the server to export traces.';
  $('timings').textContent = `Speech to text: ${data.metrics.stt_ms} ms · Language: ${data.metrics.language_ms} ms · Text to speech: ${data.metrics.tts_ms} ms · Total: ${data.metrics.total_ms} ms · Sentiment: ${analysis.sentiment.label}`;
  $('results').hidden = false;
  $('results').scrollIntoView({behavior:'smooth',block:'start'});
}
$('submit').addEventListener('click', async () => {
  if (!selectedFile || busy) return;
  clearError(); busy = true; setControls();
  $('results').hidden = true;
  $('status').textContent = 'Processing speech → language analysis → spoken recap. Transcription can take about as long as the recording.';
  const form = new FormData(); form.append('audio',selectedFile);
  try {
    const response = await fetch('/lecture-notes',{method:'POST',body:form});
    const data = await response.json().catch(() => { throw new Error('The server returned an unreadable response. Check App Service logs and try a shorter recording.'); });
    if (!response.ok) throw new Error(typeof data.error === 'string' ? data.error : 'Processing failed. Check the file format and server configuration.');
    result = data; render(data); $('status').textContent = 'Study guide ready. Review it against the original recording.';
  } catch (failure) { error(failure.message); $('status').textContent = 'Processing did not complete.'; }
  finally {busy = false;setControls();}
});
$('download').addEventListener('click', () => {
  if (!result) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
  const link = document.createElement('a');link.href = url;link.download = 'lecture-notes-result.json';link.click();
  setTimeout(() => URL.revokeObjectURL(url),1000);
});
