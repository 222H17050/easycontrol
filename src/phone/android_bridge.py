# SPDX-License-Identifier: MIT
"""Android dictation through pyjnius; a no-op on desktop so the UI can be tested."""

from __future__ import annotations


class Dictate:
    """Thin wrapper over Android's SpeechRecognizer."""

    def __init__(self) -> None:
        self.available = False
        self._recognizer = None
        self._listener = None
        self._on_text = None
        self._on_state = None
        try:
            from android import activity  # noqa: F401  (available in p4a)
            from jnius import PythonJavaClass, autoclass, java_method

            self._PythonJavaClass = PythonJavaClass
            self._java_method = java_method
            self._autoclass = autoclass
            self.available = True
        except Exception:
            pass

    def _make_listener(self):
        PythonJavaClass = self._PythonJavaClass
        java_method = self._java_method

        class Listener(PythonJavaClass):
            __javainterfaces__ = ["android/speech/RecognitionListener"]

            def __init__(self, owner):
                super().__init__()
                self.owner = owner

            @java_method("(Ljava/os/Bundle;)V")
            def onReadyForSpeech(self, params):
                self.owner._on_state("Escuchando…")

            @java_method("()V")
            def onBeginningOfSpeech(self):
                pass

            @java_method("(F)V")
            def onRmsChanged(self, rmsdb):
                pass

            @java_method("([B)V")
            def onBufferReceived(self, buffer):
                pass

            @java_method("()V")
            def onEndOfSpeech(self):
                self.owner._on_state("Escribiendo…")

            @java_method("(I)V")
            def onError(self, error):
                self.owner._on_state("No se entendió; intenta de nuevo")
                self.owner._on_state("")

            @java_method("(Ljava/os/Bundle;)V")
            def onResults(self, results):
                matches = results.getStringArrayList("results_recognition")
                if matches and len(matches):
                    self.owner._on_text(str(matches[0]))
                self.owner._on_state("")

            @java_method("(Ljava/os/Bundle;)V")
            def onPartialResults(self, partial):
                pass

            @java_method("(ILjava/os/Bundle;)V")
            def onEvent(self, event_type, params):
                pass

        return Listener(self)

    def start(self, on_text, on_state) -> None:
        self._on_text = on_text
        self._on_state = on_state
        if not self.available:
            on_state("El dictado solo está disponible en Android")
            return
        try:
            PythonActivity = self._autoclass("org.kivy.android.PythonActivity")
            context = PythonActivity.mActivity
            SpeechRecognizer = self._autoclass("android.speech.SpeechRecognizer")
            RecognizerIntent = self._autoclass("android.speech.RecognizerIntent")
            Intent = self._autoclass("android.content.Intent")
            if self._recognizer is None:
                self._listener = self._make_listener()
                self._recognizer = SpeechRecognizer.createSpeechRecognizer(context)
                self._recognizer.setRecognitionListener(self._listener)
            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, True)
            self._recognizer.startListening(intent)
        except Exception as exc:
            on_state(f"No se pudo iniciar el dictado: {exc}")

    def stop(self) -> None:
        if self._recognizer is not None:
            try:
                self._recognizer.stopListening()
            except Exception:
                pass
