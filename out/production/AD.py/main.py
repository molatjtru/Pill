import sys
import os
import time
import json
import datetime
import numpy as np
import librosa
import sounddevice as sd
import soundfile as sf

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

# ---------- 한글 폰트 (선택) ----------
FONT_FILE = "NanumGothic.ttf"
font_dir = os.path.dirname(os.path.abspath(__file__))
font_path = os.path.join(font_dir, FONT_FILE)
if os.path.exists(font_path):
    resource_add_path(font_dir)
    LabelBase.register(name="Korean", fn_regular=font_path)

def font_kw():
    return {"font_name": "Korean"} if "Korean" in LabelBase._fonts else {}

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# ---------- 로그 매니저 (알람 시간 기록 추가) ----------

class LogManager:
    def __init__(self, log_file='logs_rule.json'):
        self.log_file = resource_path(log_file)
        self.logs = []
        self.load_logs()

    def load_logs(self):
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    self.logs = json.load(f)
            except Exception:
                self.logs = []

    def save_logs(self):
        try:
            with open(self.log_file, 'w', encoding='utf-8') as f:
                json.dump(self.logs, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print("저장 오류:", e)

    def add_detection(self, alarm_time=None):
        """약통 소리 감지 시 호출. alarm_time은 예정 알람 시각(timestamp)"""
        ts = time.time()
        entry = {
            "timestamp": ts,
            "formatted_time": time.strftime("%m/%d %H:%M:%S", time.localtime(ts)),
            "alarm_time": alarm_time  # 알람 예정 시각 (없으면 None)
        }
        self.logs.append(entry)
        self.save_logs()
        return entry

    def get_total_count(self):
        return len(self.logs)

    def get_recent_logs(self, n=10):
        return self.logs[-n:]

    def get_weekly_stats(self, alarm_schedule):
        """
        지난 7일간 통계 계산.
        alarm_schedule: [(hour, minute), ...] 알람 시간 목록
        반환: {
            'total_alarms': 총 알람 횟수,
            'on_time': 제때 먹은 횟수,
            'missed': 놓친 횟수,
            'rate': 퍼센트
        }
        """
        now = time.time()
        week_ago = now - 7 * 24 * 3600

        # 지난 7일간 예상되는 알람 횟수 (하루 * 알람개수 * 7일)
        total_alarms = len(alarm_schedule) * 7

        # 제때 먹은 것: 알람 시각 ±1시간 이내 감지된 로그
        on_time = 0
        for log in self.logs:
            if log['timestamp'] < week_ago:
                continue
            detected_time = datetime.datetime.fromtimestamp(log['timestamp'])
            for (h, m) in alarm_schedule:
                alarm_dt = detected_time.replace(hour=h, minute=m, second=0, microsecond=0)
                diff = abs((detected_time - alarm_dt).total_seconds())
                if diff <= 3600:  # 1시간 이내
                    on_time += 1
                    break

        missed = max(0, total_alarms - on_time)
        rate = (on_time / total_alarms * 100) if total_alarms > 0 else 0

        return {
            'total_alarms': total_alarms,
            'on_time': on_time,
            'missed': missed,
            'rate': rate
        }

# ---------- Kivy 레이아웃 ----------

class PillDetectionLayout(FloatLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # 배경색
        with self.canvas.before:
            Color(0.95, 0.97, 1, 1)  # 연한 하늘색
            self.bg_rect = RoundedRectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_bg, size=self._update_bg)

        # 오디오 관련 기본값
        self.sr = 16000
        self.chunk_duration = 1.0
        self.audio_buffer = []
        self.stream = None
        self.timer_event = None

        # 규칙 기반 파라미터
        self.energy_threshold = 0.01
        self.high_ratio_th = 0.4

        # 메인 레이아웃
        main_layout = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(15),
                                size_hint=(1, 1))

        # 타이틀
        title = Label(text="복약 도우미", font_size='24sp', size_hint_y=None,
                      height=dp(50), bold=True, color=(0.2, 0.4, 0.8, 1), **font_kw())

        # 상태 표시
        self.status_label = Label(text="대기 중...", font_size='16sp',
                                  size_hint_y=None, height=dp(35),
                                  color=(0.3, 0.3, 0.3, 1), **font_kw())

        # 이번 주 진행률 섹션
        stats_box = BoxLayout(orientation='vertical', size_hint_y=None,
                              height=dp(120), spacing=dp(5))

        self.progress_label = Label(text="이번 주 복약률: 0%", font_size='18sp',
                                    bold=True, color=(0.2, 0.5, 0.3, 1), **font_kw())
        self.progress_bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(20))
        self.feedback_label = Label(text="아직 기록이 없습니다", font_size='14sp',
                                    color=(0.4, 0.4, 0.4, 1), **font_kw())

        stats_box.add_widget(self.progress_label)
        stats_box.add_widget(self.progress_bar)
        stats_box.add_widget(self.feedback_label)

        # 총 감지 횟수
        self.count_label = Label(text="총 감지: 0회", font_size='16sp',
                                 size_hint_y=None, height=dp(35),
                                 color=(0.3, 0.3, 0.3, 1), **font_kw())

        # 로그 영역
        self.log_label = Label(text="", size_hint_y=None, markup=True,
                               color=(0.2, 0.2, 0.2, 1), **font_kw())
        self.scroll = ScrollView(size_hint=(1, 0.4))
        self.scroll.add_widget(self.log_label)

        # 버튼 영역
        btn_box = BoxLayout(orientation='vertical', size_hint_y=None,
                            height=dp(200), spacing=dp(10))

        self.start_btn = Button(text="감지 시작", background_color=(0.3, 0.7, 0.4, 1),
                                size_hint_y=None, height=dp(45), **font_kw())
        self.stop_btn = Button(text="중지", background_color=(0.8, 0.3, 0.3, 1),
                               size_hint_y=None, height=dp(45), disabled=True, **font_kw())
        self.clear_btn = Button(text="기록 삭제", background_color=(0.6, 0.6, 0.6, 1),
                                size_hint_y=None, height=dp(40), **font_kw())
        self.report_btn = Button(text="주간 리포트 보기", background_color=(0.4, 0.5, 0.9, 1),
                                 size_hint_y=None, height=dp(45), **font_kw())

        btn_box.add_widget(self.start_btn)
        btn_box.add_widget(self.stop_btn)
        btn_box.add_widget(self.clear_btn)
        btn_box.add_widget(self.report_btn)

        # 알람 설정
        alarm_box = BoxLayout(orientation='horizontal', size_hint_y=None,
                              height=dp(40), spacing=dp(10))
        self.alarm_hour_input = TextInput(hint_text="시 (0-23)", multiline=False,
                                          input_filter="int", **font_kw())
        self.alarm_min_input = TextInput(hint_text="분 (0-59)", multiline=False,
                                         input_filter="int", **font_kw())
        self.set_alarm_btn = Button(text="⏰ 알람 설정", **font_kw())
        alarm_box.add_widget(self.alarm_hour_input)
        alarm_box.add_widget(self.alarm_min_input)
        alarm_box.add_widget(self.set_alarm_btn)

        # 레이아웃 조립
        main_layout.add_widget(title)
        main_layout.add_widget(self.status_label)
        main_layout.add_widget(stats_box)
        main_layout.add_widget(self.count_label)
        main_layout.add_widget(self.scroll)
        main_layout.add_widget(btn_box)
        main_layout.add_widget(alarm_box)

        self.add_widget(main_layout)

        # 이벤트 바인딩
        self.start_btn.bind(on_press=self.start_detection)
        self.stop_btn.bind(on_press=self.stop_detection)
        self.clear_btn.bind(on_press=self.clear_logs)
        self.set_alarm_btn.bind(on_press=self.set_alarm_time)
        self.report_btn.bind(on_press=self.show_weekly_report)

        # 로그/카운트 초기화
        self.log_manager = LogManager()
        self.count = self.log_manager.get_total_count()
        self.update_count_label()
        self.load_previous_logs()

        # 알람
        self.alarm_schedule = []  # [(hour, minute), ...]
        self.alarm_sound = SoundLoader.load("gisangnapalsori.mp3")
        Clock.schedule_interval(self.check_alarm, 1.0)

        # 감지 WAV 저장용
        self.detection_dir = resource_path("detections_rule")
        os.makedirs(self.detection_dir, exist_ok=True)

        # 월요일 자동 리포트 체크
        Clock.schedule_interval(self.check_monday_report, 3600)  # 1시간마다

        self.update_weekly_stats()

    def _update_bg(self, *args):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size

    # ---------- 로그 관련 ----------

    def load_previous_logs(self):
        logs = self.log_manager.get_recent_logs()
        if logs:
            txt = "\n".join(f"[color=555555][{l['formatted_time']}][/color]"
                            for l in reversed(logs))
        else:
            txt = "[color=888888]준비 완료! 약통 소리를 테스트하세요.[/color]"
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
        try:
            for f in os.listdir(self.detection_dir):
                if f.endswith(".wav"):
                    os.remove(os.path.join(self.detection_dir, f))
        except Exception as e:
            self.add_log(f"[color=ff0000]기록 파일 삭제 오류: {e}[/color]")
        self.count = 0
        self.update_count_label()
        self.update_log_label("[color=888888]기록이 삭제되었습니다.[/color]")
        self.update_weekly_stats()

    # ---------- 감지 ----------

    def start_detection(self, instance):
        self.status_label.text = "감지 중..."
        self.start_btn.disabled = True
        self.stop_btn.disabled = False
        self.audio_buffer = []
        try:
            self.stream = sd.InputStream(
                callback=self.audio_callback,
                channels=1,
                samplerate=self.sr,
                blocksize=int(self.sr * 0.1)
            )
            self.stream.start()
            self.timer_event = Clock.schedule_interval(
                lambda dt: self.process_audio(), self.chunk_duration
            )
        except Exception as e:
            self.add_log(f"[color=ff0000]오디오 스트림 오류: {e}[/color]")
            self.status_label.text = "오류 발생"
            self.start_btn.disabled = False
            self.stop_btn.disabled = True

    def stop_detection(self, instance):
        self.status_label.text = "⏸ 대기 중..."
        self.start_btn.disabled = False
        self.stop_btn.disabled = True
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        if self.timer_event:
            self.timer_event.cancel()
            self.timer_event = None

    def audio_callback(self, indata, frames, time_, status):
        if status:
            self.add_log(f"[color=ff9900]오디오 경고: {status}[/color]")
        self.audio_buffer.extend(indata[:, 0])

    def process_audio(self):
        need = int(self.sr * self.chunk_duration)
        if len(self.audio_buffer) < need:
            return
        chunk = np.array(self.audio_buffer[:need])
        del self.audio_buffer[:need]

        try:
            energy = np.mean(chunk ** 2)
            if energy < self.energy_threshold:
                return

            spec = np.abs(np.fft.rfft(chunk))
            freqs = np.fft.rfftfreq(len(chunk), 1 / self.sr)
            total_power = np.sum(spec)
            if total_power == 0:
                return
            high_power = np.sum(spec[freqs > 3000])
            high_ratio = high_power / total_power

            if high_ratio > self.high_ratio_th:
                self.count += 1
                self.update_count_label()
                entry = self.log_manager.add_detection()
                self.add_log(f"[color=00aa00][{entry['formatted_time']}] 약통 감지! (비율={high_ratio:.2f})[/color]")
                self.save_detection_audio(chunk, high_ratio)
                self.update_weekly_stats()
        except Exception as e:
            self.add_log(f"[color=ff0000]분석 오류: {e}[/color]")

    def save_detection_audio(self, chunk, ratio):
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.detection_dir, f"detect_{ts}_r{ratio:.2f}.wav")
        sf.write(path, chunk, self.sr)

    # ---------- 알람 ----------

    def set_alarm_time(self, instance):
        try:
            h = int(self.alarm_hour_input.text)
            m = int(self.alarm_min_input.text)
            if not (0 <= h <= 23 and 0 <= m <= 59):
                raise ValueError
            if (h, m) not in self.alarm_schedule:
                self.alarm_schedule.append((h, m))
            self.add_log(f"[color=0066ff] 알람 추가: {h:02d}:{m:02d}[/color]")
            self.update_weekly_stats()
        except ValueError:
            self.add_log("[color=ff0000] 알람 시간 형식 오류 (0–23시, 0–59분)[/color]")

    def check_alarm(self, dt):
        if not self.alarm_schedule:
            return
        now = datetime.datetime.now()
        for (h, m) in self.alarm_schedule:
            if (now.hour, now.minute, now.second) == (h, m, 0):
                self.play_alarm()

    def play_alarm(self):
        if self.alarm_sound:
            self.alarm_sound.stop()
            self.alarm_sound.play()
            self.add_log("[color=ff6600] 알람 울림![/color]")

    # ---------- 주간 통계 ----------

    def update_weekly_stats(self):
        if not self.alarm_schedule:
            self.progress_label.text = "이번 주 복약률: --"
            self.progress_bar.value = 0
            self.feedback_label.text = "알람을 설정해 주세요"
            return

        stats = self.log_manager.get_weekly_stats(self.alarm_schedule)
        rate = stats['rate']

        self.progress_label.text = f"이번 주 복약률: {rate:.0f}%"
        self.progress_bar.value = rate

        # 피드백 문구
        if rate >= 90:
            feedback = "거의 완벽하게 챙기고 계십니다!"
        elif rate >= 70:
            feedback = "대부분 잘 챙기고 계세요. 조금만 더 화이팅!"
        elif rate >= 50:
            feedback = "바쁜 한 주였던 것 같습니다. 다음 주에는 조금씩 개선해 보아요."
        else:
            feedback = "괜찮아요. 작은 목표부터 다시 시작해 볼까요?"

        self.feedback_label.text = feedback

    def check_monday_report(self, dt):
        """월요일 오전 9시에 자동으로 주간 리포트 띄우기"""
        now = datetime.datetime.now()
        if now.weekday() == 0 and now.hour == 9 and now.minute == 0:
            self.show_weekly_report(None)

    def show_weekly_report(self, instance):
        if not self.alarm_schedule:
            content = Label(text="알람을 먼저 설정해 주세요", **font_kw())
            popup = Popup(title="주간 리포트", content=content,
                          size_hint=(0.8, 0.5))
            popup.open()
            return

        stats = self.log_manager.get_weekly_stats(self.alarm_schedule)

        report_text = f"""
[b]지난 7일간 복약 기록[/b]

총 알람 횟수: {stats['total_alarms']}회
제때 먹은 횟수: {stats['on_time']}회
놓친 횟수: {stats['missed']}회

[b][color=0066ff]복약 이행률: {stats['rate']:.1f}%[/color][/b]

{self.feedback_label.text}
        """

        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        report_label = Label(text=report_text, markup=True, **font_kw())
        close_btn = Button(text="닫기", size_hint_y=None, height=50)

        content.add_widget(report_label)
        content.add_widget(close_btn)

        popup = Popup(title="주간 리포트", content=content,
                      size_hint=(0.9, 0.7))
        close_btn.bind(on_press=popup.dismiss)
        popup.open()

# ---------- 앱 ----------

class PillDetectionApp(App):
    def build(self):
        self.title = "복약 도우미"
        return PillDetectionLayout()

if __name__ == "__main__":
    PillDetectionApp().run()
