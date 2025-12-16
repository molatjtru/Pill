import sys
import os
import time
import json
import datetime
import numpy as np
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.progressbar import ProgressBar
from kivy.uix.popup import Popup
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.resources import resource_add_path
from kivy.core.audio import SoundLoader
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp


def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

# ---------- 한글 폰트 ----------
FONT_FILE = "NanumGothic.ttf"
font_dir = os.path.dirname(os.path.abspath(__file__))
font_path = os.path.join(font_dir, FONT_FILE)
if os.path.exists(font_path):
    resource_add_path(font_dir)
    LabelBase.register(name="Korean", fn_regular=font_path)

def font_kw():
    return {"font_name": "Korean"} if "Korean" in LabelBase._fonts else {}

# ---------- 로그 매니저 ----------
class LogManager:
    def __init__(self, log_file='logs.json'):
        self.log_file = resource_path(log_file)
        self.logs = []
        self.load_logs()

    def load_logs(self):
        try:
            if os.path.exists(self.log_file):
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    self.logs = json.load(f)
        except:
            self.logs = []

    def save_logs(self):
        try:
            with open(self.log_file, 'w', encoding='utf-8') as f:
                json.dump(self.logs, f, ensure_ascii=False, indent=2)
        except:
            pass

    def add_detection(self, alarm_time=None):
        ts = time.time()
        entry = {
            "timestamp": ts,
            "formatted_time": time.strftime("%m/%d %H:%M:%S", time.localtime(ts)),
            "alarm_time": alarm_time
        }
        self.logs.append(entry)
        self.save_logs()
        return entry

    def get_total_count(self):
        return len(self.logs)

    def get_recent_logs(self, n=10):
        return self.logs[-n:]

    def get_weekly_stats(self, alarm_schedule):
        now = time.time()
        week_ago = now - 7 * 24 * 3600
        total_alarms = len(alarm_schedule) * 7
        on_time = 0

        for log in self.logs:
            if log['timestamp'] < week_ago:
                continue
            try:
                detected_time = datetime.datetime.fromtimestamp(log['timestamp'])
                for (h, m) in alarm_schedule:
                    alarm_dt = detected_time.replace(hour=h, minute=m, second=0, microsecond=0)
                    diff = abs((detected_time - alarm_dt).total_seconds())
                    if diff <= 3600:
                        on_time += 1
                        break
            except:
                pass

        missed = max(0, total_alarms - on_time)
        rate = (on_time / total_alarms * 100) if total_alarms > 0 else 0
        return {'total_alarms': total_alarms, 'on_time': on_time, 'missed': missed, 'rate': rate}

class SimpleAudioRecorder:
    def __init__(self, sr=16000, callback=None):
        self.sr = sr
        self.audio_buffer = []
        self.is_recording = False
        self.callback = callback

    def start(self):
        self.is_recording = True
        self.audio_buffer = []
        Clock.schedule_interval(self._generate_audio, 0.1)

    def _generate_audio(self, dt):
        if not self.is_recording:
            return False

        buffer_size = int(self.sr * 0.1)
        t = np.linspace(0, 0.1, buffer_size)

        noise = 0.05 * np.random.randn(buffer_size)

        if np.random.rand() > 0.92:
            high_freq = 0.4 * np.sin(2 * np.pi * 4500 * t)
            click = 0.6 * np.exp(-50 * (t - 0.02)**2)
            pill_sound = high_freq * click
            chunk = noise + pill_sound
        else:
            chunk = noise

        self.audio_buffer.extend(chunk)

        if len(self.audio_buffer) >= self.sr:
            audio_chunk = np.array(self.audio_buffer[:self.sr])
            del self.audio_buffer[:self.sr]
            if self.callback:
                self.callback(audio_chunk)

        return True

    def stop(self):
        self.is_recording = False

class PillDetectionLayout(FloatLayout):
    # ---------- 테스트용 감지 추가 ----------
    def test_add_detection(self, instance):
        """
        실제 오디오 없이, 현재 시각 기준으로 감지 1회 추가 (테스트용)
        """
        self.count += 1
        self.update_count_label()
        entry = self.log_manager.add_detection()
        self.add_log(
            f"[color=00aa00][{entry['formatted_time']}]  (테스트) 약통 감지 추가[/color]"
        )
        self.update_weekly_stats()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        with self.canvas.before:
            Color(0.95, 0.97, 1, 1)
            self.bg_rect = RoundedRectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_bg, size=self._update_bg)

        self.sr = 16000
        self.chunk_duration = 1.0
        self.energy_threshold = 0.01
        self.high_ratio_th = 0.4

        self.audio_recorder = SimpleAudioRecorder(self.sr, self.process_audio)
        self.log_manager = LogManager()
        self.count = self.log_manager.get_total_count()
        self.alarm_schedule = []

        self._build_ui()
        self.load_previous_logs()
        self.alarm_sound = SoundLoader.load(resource_path("gisangnapalsori.mp3"))
        Clock.schedule_interval(self.check_alarm, 1.0)
        Clock.schedule_interval(self.check_monday_report, 3600)
        self.update_weekly_stats()

    def _update_bg(self, *args):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size

    def _build_ui(self):
        main_layout = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(15), size_hint=(1, 1))

        # 타이틀
        title = Label(text=" 복약 도우미", font_size='24sp', size_hint_y=None, height=dp(50),
                      bold=True, color=(0.2, 0.4, 0.8, 1), **font_kw())
        main_layout.add_widget(title)

        # 상태
        self.status_label = Label(text="준비 완료", font_size='16sp', size_hint_y=None, height=dp(35),
                                  color=(0.3, 0.3, 0.3, 1), **font_kw())
        main_layout.add_widget(self.status_label)

        # 주간 통계
        stats_box = BoxLayout(orientation='vertical', size_hint_y=None, height=dp(120), spacing=dp(5))
        self.progress_label = Label(text="이번 주 복약률: --", font_size='18sp', bold=True,
                                    color=(0.2, 0.5, 0.3, 1), **font_kw())
        self.progress_bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(20))
        self.feedback_label = Label(text="알람을 설정해 주세요", font_size='14sp',
                                    color=(0.4, 0.4, 0.4, 1), **font_kw())
        stats_box.add_widget(self.progress_label)
        stats_box.add_widget(self.progress_bar)
        stats_box.add_widget(self.feedback_label)
        main_layout.add_widget(stats_box)

        # 총 감지 횟수
        self.count_label = Label(text=f"총 감지: {self.count}회", font_size='16sp', size_hint_y=None,
                                 height=dp(35), color=(0.3, 0.3, 0.3, 1), **font_kw())
        main_layout.add_widget(self.count_label)

        # 로그 영역
        self.log_label = Label(text="", size_hint_y=None, markup=True, color=(0.2, 0.2, 0.2, 1), **font_kw())
        self.scroll = ScrollView(size_hint=(1, 0.35))
        self.scroll.add_widget(self.log_label)
        main_layout.add_widget(self.scroll)

        # 버튼 영역
        btn_box = BoxLayout(orientation='vertical', size_hint_y=None, height=dp(225), spacing=dp(10))
        self.start_btn = Button(text=" 감지 시작", background_color=(0.3, 0.7, 0.4, 1),
                                size_hint_y=None, height=dp(45), **font_kw())
        self.stop_btn = Button(text=" 중지", background_color=(0.8, 0.3, 0.3, 1),
                               size_hint_y=None, height=dp(45), disabled=True, **font_kw())

        # 테스트 감지 추가 버튼
        self.test_btn = Button(text=" 테스트 감지 추가", background_color=(0.2, 0.6, 0.9, 1),
                               size_hint_y=None, height=dp(45), **font_kw())

        self.clear_btn = Button(text=" 기록 삭제", background_color=(0.6, 0.6, 0.6, 1),
                                size_hint_y=None, height=dp(40), **font_kw())
        self.report_btn = Button(text=" 주간 리포트", background_color=(0.4, 0.5, 0.9, 1),
                                 size_hint_y=None, height=dp(45), **font_kw())
        btn_box.add_widget(self.start_btn)
        btn_box.add_widget(self.stop_btn)
        btn_box.add_widget(self.test_btn)
        btn_box.add_widget(self.clear_btn)
        btn_box.add_widget(self.report_btn)
        main_layout.add_widget(btn_box)

        # 알람 설정
        alarm_box = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(50), spacing=dp(10))
        self.alarm_hour_input = TextInput(hint_text="시 (0-23)", multiline=False, input_filter="int", **font_kw())
        self.alarm_min_input = TextInput(hint_text="분 (0-59)", multiline=False, input_filter="int", **font_kw())
        self.set_alarm_btn = Button(text="⏰ 알람 추가", **font_kw())
        alarm_box.add_widget(self.alarm_hour_input)
        alarm_box.add_widget(self.alarm_min_input)
        alarm_box.add_widget(self.set_alarm_btn)
        main_layout.add_widget(alarm_box)

        self.add_widget(main_layout)

        # 이벤트 연결
        self.start_btn.bind(on_press=self.start_detection)
        self.stop_btn.bind(on_press=self.stop_detection)
        self.clear_btn.bind(on_press=self.clear_logs)
        self.report_btn.bind(on_press=self.show_weekly_report)
        self.set_alarm_btn.bind(on_press=self.set_alarm_time)
        self.test_btn.bind(on_press=self.test_add_detection)  # 테스트 버튼 바인딩[web:4]

    # ---------- 로그 함수들 ----------
    def load_previous_logs(self):
        logs = self.log_manager.get_recent_logs()
        if logs:
            txt = "\n".join(f"[color=555555][{l['formatted_time']}][/color]" for l in reversed(logs))
        else:
            txt = "[color=888888]준비 완료! 감지 시작하세요.[/color]"
        self.update_log_label(txt)

    def update_log_label(self, text):
        self.log_label.text = text
        self.log_label.texture_update()
        self.log_label.height = self.log_label.texture_size[1]
        self.scroll.scroll_y = 0

    def add_log(self, text):
        lines = self.log_label.text.split("\n") if self.log_label.text else []
        lines.append(text)
        if len(lines) > 100:
            lines = lines[-100:]
        self.update_log_label("\n".join(lines))

    def update_count_label(self):
        self.count_label.text = f"총 감지: {self.count}회"

    def clear_logs(self, instance):
        self.log_manager.logs = []
        self.log_manager.save_logs()
        self.count = 0
        self.update_count_label()
        self.update_log_label("[color=888888]모든 기록이 삭제되었습니다.[/color]")
        self.update_weekly_stats()

    # ---------- 감지 엔진 ----------
    def start_detection(self, instance):
        self.status_label.text = " 감지 중... (78% 확률 테스트)"
        self.start_btn.disabled = True
        self.stop_btn.disabled = False
        self.audio_recorder.start()
        self.add_log("[color=0066ff]🔊 실시간 감지 시작[/color]")

    def stop_detection(self, instance):
        self.status_label.text = " 대기 중..."
        self.start_btn.disabled = False
        self.stop_btn.disabled = True
        self.audio_recorder.stop()
        self.add_log("[color=ff9900]감지 중지[/color]")

    def process_audio(self, chunk):
        if len(chunk) < self.sr * 0.8:
            return

        try:
            energy = np.mean(chunk ** 2)
            if energy < self.energy_threshold:
                return

            spec = np.abs(np.fft.rfft(chunk))
            freqs = np.fft.rfftfreq(len(chunk), 1.0 / self.sr)
            total_power = np.sum(spec)
            if total_power == 0:
                return

            high_power = np.sum(spec[freqs > 3000])
            high_ratio = high_power / total_power

            if high_ratio > self.high_ratio_th and energy > self.energy_threshold * 3:
                self._handle_detection(high_ratio, energy, chunk)

        except:
            pass

    def _handle_detection(self, high_ratio, energy, chunk):
        self.count += 1
        self.update_count_label()
        entry = self.log_manager.add_detection()

        Clock.schedule_once(lambda dt: self.add_log(
            f"[color=00aa00][{entry['formatted_time']}]  약통 감지!\n"
            f"   고주파비율={high_ratio:.2f} 에너지={energy:.3f}[/color]"
        ), 0)

        self.update_weekly_stats()
        self._save_detection_wav(chunk)

    def _save_detection_wav(self, chunk):
        try:
            detection_dir = resource_path("detections")
            os.makedirs(detection_dir, exist_ok=True)
            ts = time.strftime("%Y%m%d_%H%M%S")
            wav_path = os.path.join(detection_dir, f"detect_{ts}.wav")

            audio_int16 = (chunk * 32767).astype(np.int16)
            with open(wav_path, 'wb') as f:
                f.write(b'RIFF')
                f.write((36 + len(audio_int16) * 2).to_bytes(4, 'little'))
                f.write(b'WAVEfmt ')
                f.write((16).to_bytes(4, 'little'))
                f.write((1).to_bytes(2, 'little'))
                f.write((1).to_bytes(2, 'little'))
                f.write(self.sr.to_bytes(4, 'little'))
                f.write((self.sr * 2).to_bytes(4, 'little'))
                f.write((2).to_bytes(2, 'little'))
                f.write((16).to_bytes(2, 'little'))
                f.write(b'data')
                f.write((len(audio_int16) * 2).to_bytes(4, 'little'))
                f.write(audio_int16.tobytes())
        except:
            pass

    # ---------- 알람 시스템 ----------
    def set_alarm_time(self, instance):
        try:
            h = int(self.alarm_hour_input.text)
            m = int(self.alarm_min_input.text)
            if 0 <= h <= 23 and 0 <= m <= 59:
                if (h, m) not in self.alarm_schedule:
                    self.alarm_schedule.append((h, m))
                    self.alarm_hour_input.text = ""
                    self.alarm_min_input.text = ""
                    self.add_log(f"[color=0066ff] 알람 {h:02d}:{m:02d} 추가 ({len(self.alarm_schedule)}개)[/color]")
                    self.update_weekly_stats()
                else:
                    self.add_log("[color=ff9900]이미 설정된 알람입니다[/color]")
            else:
                self.add_log("[color=ff0000]0-23시, 0-59분 입력[/color]")
        except:
            self.add_log("[color=ff0000]숫자만 입력하세요[/color]")

    def check_alarm(self, dt):
        if not self.alarm_schedule:
            return True
        now = datetime.datetime.now()
        for (h, m) in self.alarm_schedule:
            if now.hour == h and now.minute == m and now.second == 0:
                self.play_alarm()
        return True

    def play_alarm(self):
        if self.alarm_sound:
            self.alarm_sound.play()
            self.add_log("[color=ff6600] 알람 울림![/color]")

    # ---------- 통계 및 리포트 ----------
    def update_weekly_stats(self):
        if not self.alarm_schedule:
            self.progress_label.text = "이번 주 복약률: --"
            self.progress_bar.value = 0
            self.feedback_label.text = "알람을 먼저 설정하세요"
            return

        stats = self.log_manager.get_weekly_stats(self.alarm_schedule)
        rate = stats['rate']
        self.progress_label.text = f"이번 주 복약률: {rate:.0f}%"
        self.progress_bar.value = rate

        if rate >= 90:
            feedback = " 완벽합니다!"
        elif rate >= 70:
            feedback = " 잘하고 계세요!"
        elif rate >= 50:
            feedback = " 조금만 더!"
        else:
            feedback = " 오늘부터 다시!"
        self.feedback_label.text = feedback

    def check_monday_report(self, dt):
        now = datetime.datetime.now()
        if now.weekday() == 0 and now.hour == 9 and now.minute == 0:
            self.show_weekly_report(None)

    def show_weekly_report(self, instance):
        if not self.alarm_schedule:
            content = Label(text="알람을 먼저 설정해 주세요", **font_kw())
            popup = Popup(title="주간 리포트", content=content, size_hint=(0.8, 0.5))
            popup.open()
            return

        stats = self.log_manager.get_weekly_stats(self.alarm_schedule)
        report_text = (
            f"[b] 지난 7일 복약 기록[/b]\n\n"
            f"총 알람: {stats['total_alarms']}회\n"
            f"제때 복용: {stats['on_time']}회\n"
            f"놓침: {stats['missed']}회\n\n"
            f"[b][color=0066ff]이행률: {stats['rate']:.1f}%[/color][/b]"
        )

        content = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(10))
        report_label = Label(text=report_text, markup=True, halign="center", **font_kw())
        close_btn = Button(text="닫기", size_hint_y=None, height=dp(50), **font_kw())
        content.add_widget(report_label)
        content.add_widget(close_btn)

        popup = Popup(title="주간 복약 리포트", content=content, size_hint=(0.9, 0.7))
        close_btn.bind(on_press=popup.dismiss)
        popup.open()

class PillDetectionApp(App):
    def build(self):
        self.title = "복약 도우미 v1.1"
        return PillDetectionLayout()

if __name__ == "__main__":
    PillDetectionApp().run()
