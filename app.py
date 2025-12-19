import streamlit as st
import whisper
import tempfile
import os
import numpy as np
import pyaudio
import wave
import threading
import queue
import time
from googletrans import Translator

# ----------------- PAGE CONFIG -----------------
st.set_page_config(page_title="🎧 Smart Caption & Notes Generator", page_icon="🪄", layout="wide")
st.title("🎧 AI Smart Caption & Lecture Notes Generator")
st.write("📌 Upload audio/video, record mic, or capture system audio to get instant captions & translations.")

# ----------------- LOAD WHISPER MODEL -----------------
@st.cache_resource
def load_model():
    return whisper.load_model("base")

model = load_model()
translator = Translator()

# ----------------- TRANSLATION FUNCTION -----------------
def translate_text(text, target_lang):
    try:
        translated = translator.translate(text, dest=target_lang)
        return translated.text
    except Exception as e:
        return f"⚠️ Translation error: {e}"

# ----------------- NAVIGATION -----------------
col1, col2 = st.columns([2, 3])
with col1:
    st.markdown("### 🪄 Smart Caption & Notes Generator")
with col2:
    mode = st.radio(
        "Select Mode",
        ("📁 File Upload Mode", "🎤 Mic Recording Mode", "💻 System Audio Mode"),
        horizontal=True
    )

# ----------------- TRANSLATION -----------------
translate_option = st.checkbox("🌐 Translate Transcript")
target_language = "en"
if translate_option:
    lang_choice = st.selectbox(
        "Select target language",
        ["en (English)", "te (Telugu)", "hi (Hindi)", "ta (Tamil)", "ml (Malayalam)", "kn (Kannada)"]
    )
    target_language = lang_choice.split()[0]

# ----------------- FILE UPLOAD -----------------
if mode == "📁 File Upload Mode":
    st.subheader("📁 Upload Audio or Video File")
    uploaded_file = st.file_uploader(
        "Choose a file to transcribe",
        type=["mp3", "mp4", "wav", "mkv", "mov", "avi"]
    )

    if uploaded_file is not None:
        st.success(f"✅ File uploaded: {uploaded_file.name}")
        if st.button("🪄 Start Transcription"):
            with st.spinner("⏳ Transcribing..."):
                with tempfile.NamedTemporaryFile(delete=False) as tmp:
                    tmp.write(uploaded_file.read())
                    temp_path = tmp.name

                result = model.transcribe(temp_path)
                transcription_text = result["text"]

                st.success("✅ Transcription completed!")
                st.subheader("📝 Transcript:")
                st.write(transcription_text)

                if translate_option:
                    st.subheader("🌐 Translation:")
                    translated_text = translate_text(transcription_text, target_language)
                    st.write(translated_text)

                os.remove(temp_path)

# ----------------- MIC RECORDING -----------------
elif mode == "🎤 Mic Recording Mode":
    st.subheader("🎤 Record Audio from Microphone")
    duration = st.slider("⏱️ Recording Duration (seconds)", 5, 60, 15)

    if st.button("🎙️ Start Recording"):
        st.info("Recording... Speak clearly 🎧")

        RATE = 16000
        CHANNELS = 1
        FORMAT = pyaudio.paInt16
        CHUNK = 1024
        p = pyaudio.PyAudio()
        frames = []

        stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)

        def record():
            for _ in range(0, int(RATE / CHUNK * duration)):
                data = stream.read(CHUNK)
                frames.append(data)

        t = threading.Thread(target=record)
        t.start()
        t.join()

        stream.stop_stream()
        stream.close()
        p.terminate()

        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            wf = wave.open(tmp.name, 'wb')
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(p.get_sample_size(FORMAT))
            wf.setframerate(RATE)
            wf.writeframes(b''.join(frames))
            wf.close()
            audio_path = tmp.name

        st.success("✅ Recording finished. Transcribing...")
        result = model.transcribe(audio_path)
        transcription_text = result["text"]

        st.subheader("📝 Transcript:")
        st.write(transcription_text)

        if translate_option:
            st.subheader("🌐 Translation:")
            translated_text = translate_text(transcription_text, target_language)
            st.write(translated_text)

        os.remove(audio_path)

# ----------------- SYSTEM AUDIO MODE (LIVE) -----------------
elif mode == "💻 System Audio Mode":
    st.subheader("💻 Live System Audio Transcription")
    st.info("Set your output device to **VB-Audio Cable** to capture system audio in real time.")

    placeholder = st.empty()
    is_listening = st.session_state.get("listening", False)

    def start_system_audio_capture():
        RATE = 16000
        CHANNELS = 2
        FORMAT = pyaudio.paInt16
        CHUNK = 4096

        audio_queue = queue.Queue()
        p = pyaudio.PyAudio()

        stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)

        def read_audio():
            while st.session_state.get("listening", False):
                data = stream.read(CHUNK)
                audio_queue.put(data)

        threading.Thread(target=read_audio, daemon=True).start()

        while st.session_state.get("listening", False):
            if not audio_queue.empty():
                # Collect small chunks for near real-time transcription
                frames = []
                for _ in range(10):  # ~2 seconds
                    if not audio_queue.empty():
                        frames.append(audio_queue.get())
                if frames:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                        wf = wave.open(tmp.name, 'wb')
                        wf.setnchannels(CHANNELS)
                        wf.setsampwidth(p.get_sample_size(FORMAT))
                        wf.setframerate(RATE)
                        wf.writeframes(b''.join(frames))
                        wf.close()
                        audio_path = tmp.name

                    try:
                        result = model.transcribe(audio_path)
                        text = result["text"]
                        if translate_option:
                            text = f"{text}\n🌐 {translate_text(text, target_language)}"
                        placeholder.markdown(f"### 📝 Live Transcript\n{text}")
                    except Exception as e:
                        placeholder.warning(f"⚠️ {e}")
                    finally:
                        os.remove(audio_path)

        stream.stop_stream()
        stream.close()
        p.terminate()

    colA, colB = st.columns(2)
    with colA:
        if not is_listening and st.button("▶️ Start Listening"):
            st.session_state["listening"] = True
            threading.Thread(target=start_system_audio_capture, daemon=True).start()
    with colB:
        if is_listening and st.button("⏹️ Stop Listening"):
            st.session_state["listening"] = False

# ----------------- FOOTER -----------------
st.markdown("---")
st.caption("🚀 Built with Streamlit | Whisper | PyAudio | Google Translate API")