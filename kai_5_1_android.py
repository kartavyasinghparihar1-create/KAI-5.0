#!/usr/bin/env python3
"""
KAI 5.1 Android-style chat UI.
Keep this file in the SAME folder as kai_5_integrated.py.

Requirements:
- Pydroid 3
- Kivy installed in Pydroid 3 (use its compatible Kivy installation/plugin)
- Optional Android TTS through PyJNIus, if available in the Pydroid environment

Voice input:
- Use the microphone on your Android keyboard to dictate into the message box.
  This uses Android's keyboard speech input and avoids unreliable microphone
  packages. KAI's own spoken replies use Android TextToSpeech when available.
"""

from kivy.config import Config
Config.set("graphics", "width", "420")
Config.set("graphics", "height", "780")
Config.set("graphics", "resizable", True)

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.graphics import Color, RoundedRectangle

import kai_5_integrated as kai


BG = (0.035, 0.047, 0.075, 1)
PANEL = (0.075, 0.095, 0.14, 1)
ACCENT = (0.20, 0.72, 0.67, 1)
USER_BUBBLE = (0.10, 0.25, 0.34, 1)
KAI_BUBBLE = (0.10, 0.13, 0.20, 1)
TEXT = (0.92, 0.95, 1, 1)
MUTED = (0.60, 0.68, 0.78, 1)

Window.clearcolor = BG


class AndroidVoice:
    def __init__(self):
        self.tts = None
        self.status = "Text-to-speech unavailable"
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
            Locale = autoclass("java.util.Locale")
            self.tts = TextToSpeech(PythonActivity.mActivity, None)
            self.tts.setLanguage(Locale.getDefault())
            self.status = "Android speech output ready"
        except Exception as exc:
            self.status = "Speech output unavailable: " + str(exc)

    def speak(self, text):
        if not self.tts:
            return False
        try:
            # TextToSpeech.QUEUE_FLUSH = 0
            self.tts.speak(str(text)[:3500], 0, None, "kai_reply")
            return True
        except Exception:
            return False


class Bubble(BoxLayout):
    def __init__(self, speaker, message, **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None,
                         padding=(dp(12), dp(9)), spacing=dp(4), **kwargs)
        self.bind(minimum_height=self.setter("height"))

        name_color = ACCENT if speaker == "KAI" else (0.45, 0.75, 1, 1)
        title = Label(
            text=speaker,
            color=name_color,
            bold=True,
            font_size="12sp",
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle"
        )
        title.bind(size=lambda obj, size: setattr(obj, "text_size", size))
        body = Label(
            text=message,
            color=TEXT,
            font_size="15sp",
            size_hint_y=None,
            halign="left",
            valign="top"
        )
        body.bind(width=lambda obj, width: setattr(obj, "text_size", (width, None)))
        body.bind(texture_size=lambda obj, size: setattr(obj, "height", size[1] + dp(3)))
        self.add_widget(title)
        self.add_widget(body)

        with self.canvas.before:
            Color(*(USER_BUBBLE if speaker == "YOU" else KAI_BUBBLE))
            self.bg_rect = RoundedRectangle(radius=[dp(14)])
        self.bind(pos=self._update_rect, size=self._update_rect)

    def _update_rect(self, *_):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size


class KaiApp(App):
    title = "KAI 5.1"

    def build(self):
        self.voice = AndroidVoice()
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))

        with root.canvas.before:
            Color(*BG)
            self.root_bg = RoundedRectangle(pos=root.pos, size=root.size)
        root.bind(pos=self._update_root, size=self._update_root)

        header = BoxLayout(size_hint_y=None, height=dp(62), spacing=dp(10))
        brand = BoxLayout(orientation="vertical", spacing=dp(1))
        brand.add_widget(Label(
            text="[b]KAI 5.1[/b]",
            markup=True, color=TEXT, font_size="21sp",
            halign="left", valign="middle"
        ))
        self.status = Label(
            text="OFFLINE-FIRST ASSISTANT",
            color=MUTED, font_size="10sp",
            halign="left", valign="middle"
        )
        brand.add_widget(self.status)
        header.add_widget(brand)

        self.voice_button = Button(
            text="VOICE ON",
            size_hint_x=None, width=dp(95),
            background_normal="", background_color=ACCENT,
            color=(0.02, 0.08, 0.10, 1), bold=True
        )
        self.voice_enabled = True
        self.voice_button.bind(on_release=self.toggle_voice)
        header.add_widget(self.voice_button)
        root.add_widget(header)

        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.messages = GridLayout(cols=1, spacing=dp(9), size_hint_y=None,
                                   padding=(0, dp(5)))
        self.messages.bind(minimum_height=self.messages.setter("height"))
        self.scroll.add_widget(self.messages)
        root.add_widget(self.scroll)

        quick = GridLayout(cols=3, size_hint_y=None, height=dp(40), spacing=dp(6))
        for label, command in [
            ("Help", "help"),
            ("Recall", "recall"),
            ("Model", "model status")
        ]:
            button = Button(
                text=label, background_normal="",
                background_color=PANEL, color=TEXT
            )
            button.bind(on_release=lambda _btn, value=command: self.quick_send(value))
            quick.add_widget(button)
        root.add_widget(quick)

        composer = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(7))
        self.input = TextInput(
            hint_text="Message KAI...",
            multiline=False,
            background_normal="",
            background_active="",
            background_color=PANEL,
            foreground_color=TEXT,
            hint_text_color=MUTED,
            cursor_color=ACCENT,
            padding=(dp(12), dp(15)),
            font_size="15sp"
        )
        self.input.bind(on_text_validate=lambda *_: self.send_message())
        composer.add_widget(self.input)

        send = Button(
            text="SEND", size_hint_x=None, width=dp(76),
            background_normal="", background_color=ACCENT,
            color=(0.02, 0.08, 0.10, 1), bold=True
        )
        send.bind(on_release=lambda *_: self.send_message())
        composer.add_widget(send)
        root.add_widget(composer)

        self.add_message("KAI", "KAI is ready. Type help to see commands.")
        self.add_message("KAI", self.voice.status)
        return root

    def _update_root(self, widget, *_):
        self.root_bg.pos = widget.pos
        self.root_bg.size = widget.size

    def add_message(self, speaker, message):
        bubble = Bubble(speaker, str(message))
        self.messages.add_widget(bubble)
        Clock.schedule_once(lambda *_: setattr(self.scroll, "scroll_y", 0), 0.08)

    def toggle_voice(self, *_):
        self.voice_enabled = not self.voice_enabled
        self.voice_button.text = "VOICE ON" if self.voice_enabled else "VOICE OFF"
        self.voice_button.background_color = ACCENT if self.voice_enabled else PANEL

    def quick_send(self, text):
        self.input.text = text
        self.send_message()

    def send_message(self):
        user_text = self.input.text.strip()
        if not user_text:
            return

        self.input.text = ""
        self.add_message("YOU", user_text)

        try:
            answer = kai.respond(user_text)
            kai.save_history(user_text, answer)
        except Exception as exc:
            answer = "I encountered an error: " + str(exc)

        self.add_message("KAI", answer)

        if self.voice_enabled:
            # TTS runs after the response is added to the interface.
            Clock.schedule_once(lambda _dt: self.voice.speak(answer), 0.15)


if __name__ == "__main__":
    KaiApp().run()
