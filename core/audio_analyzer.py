import numpy as np
from scipy import signal
from scipy.io import wavfile
import io


def analyze_audio(audio_bytes: bytes) -> dict:
    """
    Analyze WAV audio data and return dominant frequencies and RMS level.
    Accepts raw WAV bytes (including those generated from browser MediaRecorder → WAV).
    """
    try:
        rate, data = wavfile.read(io.BytesIO(audio_bytes))
    except Exception as e:
        return {"error": f"No se pudo leer el audio: {e}"}

    # Convert to mono float
    if len(data.shape) > 1:
        data = data.mean(axis=1)
    data = data.astype(np.float64)
    max_val = np.max(np.abs(data))
    if max_val == 0:
        return {"error": "Audio vacío o silencioso"}
    data /= max_val

    n = len(data)
    duration = n / rate

    # FFT — only analyse up to 4 kHz (relevant noise range)
    freqs = np.fft.rfftfreq(n, d=1.0 / rate)
    magnitude = np.abs(np.fft.rfft(data))

    mask = (freqs >= 20) & (freqs <= 4000)
    f_filtered = freqs[mask]
    m_filtered = magnitude[mask]

    # Find peaks with minimum prominence
    min_height = np.max(m_filtered) * 0.08
    peaks, _ = signal.find_peaks(m_filtered, height=min_height, distance=15)

    if len(peaks) == 0:
        dominant = [round(float(f_filtered[np.argmax(m_filtered)]), 1)]
    else:
        sorted_peaks = sorted(peaks, key=lambda i: m_filtered[i], reverse=True)
        dominant = [round(float(f_filtered[i]), 1) for i in sorted_peaks[:5]]

    rms = float(np.sqrt(np.mean(data ** 2)))
    db_approx = round(20 * np.log10(rms + 1e-9) + 94, 1)  # rough dBSPL estimate

    return {
        "dominant_frequencies_hz": dominant,
        "estimated_db": db_approx,
        "duration_s": round(duration, 2),
        "sample_rate_hz": rate,
        "note": "Estimación basada en el espectro relativo. Para dB calibrados usa un sonómetro.",
    }
