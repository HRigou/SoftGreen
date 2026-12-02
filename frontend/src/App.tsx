import { useEffect, useState } from 'react';
import { submitSoilVideo } from './api/client';
import type { VideoFrameMetric, VideoReportResponse } from './types';

const fieldLabels = { cotton: 'Coton', weed: 'Adventices' } as const;

function App() {
  const [video, setVideo] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [playbackTime, setPlaybackTime] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<VideoReportResponse | null>(null);

  useEffect(() => {
    if (!video) {
      setPreviewUrl('');
      return;
    }
    const url = URL.createObjectURL(video);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [video]);

  async function analyze(file: File) {
    setVideo(file);
    setPlaybackTime(0);
    setLoading(true);
    setError('');
    setResult(null);
    try {
      setResult(await submitSoilVideo(file));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Analyse impossible.');
    } finally {
      setLoading(false);
    }
  }

  const nearestFrame = result?.frame_metrics.reduce<VideoFrameMetric | undefined>(
    (nearest, frame) => !nearest || Math.abs(frame.timestamp_sec - playbackTime) <
      Math.abs(nearest.timestamp_sec - playbackTime) ? frame : nearest,
    undefined
  );
  const cottonBoxes = nearestFrame && Math.abs(nearestFrame.timestamp_sec - playbackTime) <= 0.4
    ? nearestFrame.detections?.filter((box) => box.label === 'cotton') ?? []
    : [];

  return (
    <main className="page">
      <section className="card">
        <h1>SoftGreen</h1>
        <label>
          Vidéo de champ
          <input type="file" accept="video/*" disabled={loading} onChange={(event) => {
            const file = event.currentTarget.files?.[0];
            event.currentTarget.value = '';
            if (file) void analyze(file);
          }} />
        </label>
        {loading && <p role="status">Analyse de la vidéo en cours…</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </section>

      {previewUrl && (
        <section className="card preview">
          <h2>Aperçu</h2>
          <div className="video-overlay">
            <video key={previewUrl} controls playsInline preload="metadata" src={previewUrl}
              onTimeUpdate={(event) => setPlaybackTime(event.currentTarget.currentTime)}
              onSeeking={(event) => setPlaybackTime(event.currentTarget.currentTime)} />
            {cottonBoxes.map((box, index) => (
              <div className="cotton-box" key={index} style={{
                left: `${box.x * 100}%`,
                top: `${box.y * 100}%`,
                width: `${box.width * 100}%`,
                height: `${box.height * 100}%`
              }}>
                <span>Coton · {Math.round(box.confidence * 100)} %</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {result && (
        <section className="card results">
          <h2>Rapport de détection</h2>
          <p><strong>{result.video_name}</strong></p>
          <p>{result.frames_analyzed} images analysées · {result.duration_sec.toFixed(1)} s de vidéo</p>
          {result.notes.some((note) => note.includes('yolov8_onnx')) && (
            <ul>
              {Object.entries(fieldLabels).map(([id, label]) => {
                const count = result.classes_frequency[id] ?? 0;
                const first = result.frame_metrics.find((frame) => frame.classes_detected.includes(id));
                return (
                  <li key={id}>
                    <strong>{label}</strong> · {count > 0
                      ? `détection sur ${count}/${result.frames_analyzed} images${first ? `, première observation à ${first.timestamp_sec.toFixed(1)} s` : ''}`
                      : 'aucune détection dans les images analysées'}
                  </li>
                );
              })}
            </ul>
          )}
          <p className="warn">{result.warning}</p>
          {result.preview_visual_urls.length > 0 && (
            <>
              <h3>Images analysées</h3>
              <div className="preview-grid">
                {result.preview_visual_urls.map((url) => (
                  <img key={url} src={url} alt="Image extraite avec résultat de l’analyse" />
                ))}
              </div>
            </>
          )}
        </section>
      )}
    </main>
  );
}

export default App;
