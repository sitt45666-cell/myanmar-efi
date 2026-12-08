import os
import glob
import math
import random
import threading
import time
import hashlib
import json
import uuid
from datetime import datetime, timedelta
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.progressbar import ProgressBar
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.core.clipboard import Clipboard

Window.clearcolor = (0.06, 0.07, 0.08, 1)

SECRET_SALT = "MYANMAR_EFI_2026_MASTER_SECRET_KEY"


def find_system_myanmar_font():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for fname in ["Padauk-Regular.ttf", "mm_font.ttf"]:
        local_font = os.path.join(base_dir, fname)
        if os.path.exists(local_font) and os.path.getsize(local_font) > 10000:
            return local_font

    font_dirs = [
        "/system/fonts/*.ttf",
        "/system/fonts/*.otf",
        "/system/product/fonts/*.ttf",
        "/system/system_ext/fonts/*.ttf",
        "/data/system/theme/fonts/*.ttf"
    ]
    all_fonts = []
    for d in font_dirs:
        all_fonts.extend(glob.glob(d))

    all_fonts.sort(key=lambda x: (
        0 if "padauk" in x.lower() else (1 if "myanmar" in x.lower() else 2), x
    ))

    for font_path in all_fonts:
        try:
            with open(font_path, "rb") as f:
                data = f.read()
                if b"cmap" in data and (b"\x10\x00" in data):
                    return font_path
        except Exception:
            continue
    return "Roboto"


MM_FONT = find_system_myanmar_font()


def format_mixed_text(text):
    result = []
    en_buf = []
    for ch in text:
        if ord(ch) < 128 and ch != ' ':
            en_buf.append(ch)
        else:
            if en_buf:
                result.append(f"[font=Roboto]{''.join(en_buf)}[/font]")
                en_buf = []
            result.append(ch)
    if en_buf:
        result.append(f"[font=Roboto]{''.join(en_buf)}[/font]")
    return "".join(result)


try:
    from jnius import autoclass
    BluetoothAdapter = autoclass('android.bluetooth.BluetoothAdapter')
    UUID = autoclass('java.util.UUID')
    ANDROID_AVAILABLE = True
except Exception:
    ANDROID_AVAILABLE = False


def get_device_id():
    try:
        if ANDROID_AVAILABLE:
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            SettingsSecure = autoclass('android.provider.Settings$Secure')
            context = PythonActivity.mActivity
            android_id = SettingsSecure.getString(context.getContentResolver(), SettingsSecure.ANDROID_ID)
            if android_id and android_id != "9774d56d682e549c":
                raw = f"EFI-{android_id}".encode('utf-8')
                return "EFI-" + hashlib.sha256(raw).hexdigest()[:10].upper()
    except Exception:
        pass

    base_dir = os.path.dirname(os.path.abspath(__file__))
    id_file = os.path.join(base_dir, ".device_uid.dat")
    if os.path.exists(id_file):
        try:
            with open(id_file, "r") as f:
                saved = f.read().strip()
                if saved.startswith("EFI-"):
                    return saved
        except Exception:
            pass

    node = str(uuid.getnode()).encode('utf-8')
    new_id = "EFI-" + hashlib.sha256(node).hexdigest()[:10].upper()
    try:
        with open(id_file, "w") as f:
            f.write(new_id)
    except Exception:
        pass
    return new_id


def compute_signature(device_id, user_name, plan_code, expiry_str):
    clean_name = user_name.strip().upper()
    payload = f"{SECRET_SALT}|{device_id.strip().upper()}|{clean_name}|{plan_code}|{expiry_str}"
    digest = hashlib.sha256(payload.encode('utf-8')).hexdigest().upper()
    return f"{digest[:4]}-{digest[4:8]}-{digest[8:12]}"


def verify_license_key(device_id, user_name, license_key):
    try:
        parts = license_key.strip().upper().split("-")
        if len(parts) != 5:
            return False, "Key ပုံစံ မှားယွင်းနေပါသည်။", None

        plan_code = parts[0]
        expiry_str = parts[1]
        provided_sig = f"{parts[2]}-{parts[3]}-{parts[4]}"

        if plan_code not in ["1D", "1M", "1Y", "LT"]:
            return False, "Plan အမျိုးအစား မမှန်ကန်ပါ။", None

        expected_sig = compute_signature(device_id, user_name, plan_code, expiry_str)
        if provided_sig != expected_sig:
            return False, "အမည် (Name) သို့မဟုတ် License Key မှားယွင်းနေပါသည်။", None

        if plan_code != "LT":
            exp_date = datetime.strptime(expiry_str, "%Y%m%d").replace(hour=23, minute=59, second=59)
            if datetime.now() > exp_date:
                return False, f"သက်တမ်းကုန်ဆုံးသွားပါပြီ ({exp_date.strftime('%Y-%m-%d')})။", None

        return True, "အောင်မြင်ပါသည်", {"plan": plan_code, "expiry": expiry_str}
    except Exception:
        return False, "Key စစ်ဆေးမှု မအောင်မြင်ပါ။", None


BRAND_DTC = {
    "Universal (OBD-II)": {
        "P0107": "MAP Sensor Low (လေဖိအားဆင်ဆာ ဗို့အားနည်း)",
        "P0112": "IAT Sensor Low (လေဝင်အပူချိန်ဆင်ဆာ ဗို့အားနည်း)",
        "P0117": "ECT Temp Low (အင်ဂျင်အပူချိန်ဆင်ဆာ ချို့ယွင်း)",
        "P0122": "TPS Low (လီဗာဆင်ဆာ ဗို့အားနည်း)",
        "P0131": "O2 Sensor Low (အိတ်ဇော O2 ဆင်ဆာ ချို့ယွင်း)",
        "P0201": "Injector Fault (ဆီဖြန်းနော်ဇယ် ချို့ယွင်း)",
        "P0335": "CKP Sensor (ကရိုင်းဆင်ဆာ ချို့ယွင်း)",
        "P0351": "Ignition Coil (ပလပ်မီးပွားကွိုင် ချို့ယွင်း)",
        "P0562": "Battery Low (ဘက်ထရီ ဗို့အားနည်း)"
    },
    "Honda": {
        "P0505": "Honda IACV Fault (အိုင်ဒယ်လေထိန်းမော်တာ ချို့ယွင်း)",
        "P0122": "Honda TPS Low (လီဗာဆင်ဆာ Reset ချိန်ရန်လို)",
        "P1607": "Honda ECU Internal Error (ECU အတွင်းပိုင်း ချို့ယွင်း)"
    },
    "Yamaha": {
        "P0505": "Yamaha ISC Valve (အိုင်ဒယ်ထိန်း ဗို့အား/မော်တာ ချို့ယွင်း)",
        "P1500": "Yamaha Side Stand (ဘေးဒေါက် ဆင်ဆာ ချို့ယွင်း)",
        "P1601": "Yamaha Smart Key Error (သော့စနစ် ဆက်သွယ်မှုမှား)"
    },
    "Suzuki": {
        "P1654": "Suzuki STP Sensor (အရန်လီဗာဆင်ဆာ ချို့ယွင်း)",
        "P1655": "Suzuki STVA Actuator (အရန်လီဗာမော်တာ ချို့ယွင်း)"
    }
}


class CardBox(BoxLayout):
    def __init__(self, bg_color=(0.11, 0.12, 0.14, 1), **kwargs):
        super().__init__(**kwargs)
        self.bg_color = bg_color
        with self.canvas.before:
            Color(*self.bg_color)
            self.rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[10])
        self.bind(pos=self._update_rect, size=self._update_rect)

    def _update_rect(self, *args):
        self.rect.pos = self.pos
        self.rect.size = self.size


class ActivationScreen(BoxLayout):
    def __init__(self, device_id, on_unlock_callback, status_note="", **kwargs):
        super().__init__(orientation='vertical', padding=18, spacing=12, **kwargs)
        self.device_id = device_id
        self.on_unlock = on_unlock_callback

        self.add_widget(Label(text="[b]MYANMAR EFI PRO[/b]", markup=True,
                              font_size='22sp', color=(0.0, 0.9, 0.46, 1), size_hint_y=0.10))

        self.add_widget(Label(text=format_mixed_text("လိုင်စင် အသက်သွင်းရန် (Device Activation)"), markup=True,
                              font_name=MM_FONT, font_size='14sp', color=(0.85, 0.85, 0.85, 1), size_hint_y=0.07))

        id_card = CardBox(orientation='vertical', padding=[12, 10], spacing=6, size_hint_y=0.22)
        id_card.add_widget(Label(text=format_mixed_text("သင့်ဖုန်း၏ Device ID (Admin ထံ ပို့ပေးပါ)"), markup=True,
                                 font_name=MM_FONT, font_size='12sp', color=(0.7, 0.7, 0.7, 1)))

        id_row = BoxLayout(orientation='horizontal', spacing=8)
        self.id_lbl = Label(text=self.device_id, font_size='18sp', bold=True, color=(1.0, 0.84, 0.0, 1))
        id_row.add_widget(self.id_lbl)

        copy_btn = Button(text="Copy ID", font_size='13sp', bold=True, size_hint_x=0.35,
                          background_color=(0.15, 0.47, 1.0, 1))
        copy_btn.bind(on_press=self.copy_id)
        id_row.add_widget(copy_btn)
        id_card.add_widget(id_row)
        self.add_widget(id_card)

        form_card = CardBox(orientation='vertical', padding=[12, 12], spacing=8, size_hint_y=0.38)
        form_card.add_widget(Label(text=format_mixed_text("ဝယ်ယူသူ အမည် (Customer Name)"), markup=True,
                                   font_name=MM_FONT, font_size='12sp', color=(0.8, 0.8, 0.8, 1), size_hint_y=0.2))
        self.name_input = TextInput(hint_text="Enter Name", multiline=False, font_name=MM_FONT,
                                    font_size='15sp', size_hint_y=0.3, padding=[10, 8])
        form_card.add_widget(self.name_input)

        form_card.add_widget(Label(text=format_mixed_text("လိုင်စင်ကီး (License Key)"), markup=True,
                                   font_name=MM_FONT, font_size='12sp', color=(0.8, 0.8, 0.8, 1), size_hint_y=0.2))
        self.key_input = TextInput(hint_text="XX-YYYYMMDD-XXXX-XXXX-XXXX", multiline=False,
                                   font_size='14sp', size_hint_y=0.3, padding=[10, 8])
        form_card.add_widget(self.key_input)
        self.add_widget(form_card)

        self.msg_lbl = Label(text=format_mixed_text(status_note), markup=True, font_name=MM_FONT,
                             font_size='12sp', color=(1.0, 0.35, 0.35, 1), size_hint_y=0.10)
        self.add_widget(self.msg_lbl)

        activate_btn = Button(text=format_mixed_text("အသက်သွင်းမည် (Activate)"), markup=True,
                              font_name=MM_FONT, font_size='15sp', bold=True, size_hint_y=0.13,
                              background_color=(0.0, 0.78, 0.32, 1))
        activate_btn.bind(on_press=self.do_activate)
        self.add_widget(activate_btn)

    def copy_id(self, instance):
        Clipboard.copy(self.device_id)
        self.msg_lbl.text = format_mixed_text("Device ID ကို Copy ကူးပြီးပါပြီ!")
        self.msg_lbl.color = (0.0, 0.9, 0.46, 1)

    def do_activate(self, instance):
        name = self.name_input.text.strip()
        key = self.key_input.text.strip()
        if not name or not key:
            self.msg_lbl.text = format_mixed_text("အမည်နှင့် License Key နှစ်ခုလုံး ဖြည့်သွင်းပါ။")
            self.msg_lbl.color = (1.0, 0.35, 0.35, 1)
            return

        valid, msg, info = verify_license_key(self.device_id, name, key)
        if valid:
            self.on_unlock(name, key, info)
        else:
            self.msg_lbl.text = format_mixed_text(msg)
            self.msg_lbl.color = (1.0, 0.35, 0.35, 1)


class RpmLedBar(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(size_hint_y=0.45, **kwargs)
        self.rpm = 0
        self.max_rpm = 12000
        self.total_bars = 32
        self.bind(pos=self.redraw, size=self.redraw)

    def set_rpm(self, rpm):
        self.rpm = max(0, min(rpm, self.max_rpm))
        self.redraw()

    def redraw(self, *args):
        self.canvas.clear()
        with self.canvas:
            Color(0.07, 0.08, 0.09, 1)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[6])

            pad = 4
            avail_w = self.width - (pad * 2)
            bar_w = (avail_w / self.total_bars) - 3
            bar_h = self.height - (pad * 2)
            active_bars = int((self.rpm / self.max_rpm) * self.total_bars)

            for i in range(self.total_bars):
                x = self.x + pad + i * (bar_w + 3)
                y = self.y + pad
                if i < active_bars:
                    ratio = i / self.total_bars
                    if ratio < 0.55:
                        Color(0.0, 0.9, 0.46, 1)
                    elif ratio < 0.78:
                        Color(1.0, 0.84, 0.0, 1)
                    else:
                        Color(1.0, 0.18, 0.18, 1)
                else:
                    Color(0.18, 0.2, 0.22, 1)
                Rectangle(pos=(x, y), size=(max(2, bar_w), bar_h))


class MyanmarSmartEfiMobile(BoxLayout):
    def __init__(self, user_name, license_info, **kwargs):
        super().__init__(orientation='vertical', padding=10, spacing=8, **kwargs)
        self.user_name = user_name
        self.license_info = license_info
        self.socket = None
        self.in_stream = None
        self.out_stream = None
        self.is_connected = False
        self.is_streaming = False
        self.is_demo = False
        self.demo_step = 0.0

        top_bar = CardBox(orientation='horizontal', size_hint_y=0.10, padding=[8, 6], spacing=6)
        plan_txt = "Lifetime" if license_info.get("plan") == "LT" else license_info.get("expiry", "")
        top_bar.add_widget(Label(text=f"[b]EFI PRO[/b] ({user_name})", markup=True,
                                 font_name=MM_FONT, font_size='12sp', color=(0.0, 0.9, 0.46, 1), size_hint_x=0.36))

        self.brand_spinner = Spinner(
            text="Universal (OBD-II)",
            values=list(BRAND_DTC.keys()),
            font_size='11sp',
            size_hint_x=0.28,
            background_color=(0.18, 0.2, 0.24, 1)
        )
        top_bar.add_widget(self.brand_spinner)

        self.demo_btn = Button(text=format_mixed_text("Demo စမ်းမည်"), markup=True,
                               font_name=MM_FONT, font_size='12sp',
                               size_hint_x=0.18, background_color=(1.0, 0.55, 0.0, 1))
        self.demo_btn.bind(on_press=self.toggle_demo)
        top_bar.add_widget(self.demo_btn)

        self.conn_btn = Button(text="ချိတ်ဆက်မည်", font_name=MM_FONT, font_size='12sp',
                               size_hint_x=0.18, background_color=(0.15, 0.47, 1.0, 1))
        self.conn_btn.bind(on_press=self.toggle_connection)
        top_bar.add_widget(self.conn_btn)
        self.add_widget(top_bar)

        rpm_card = CardBox(orientation='vertical', size_hint_y=0.22, padding=[12, 8], spacing=6)
        rpm_top = BoxLayout(size_hint_y=0.55)
        self.rpm_num_lbl = Label(text="0", font_size='38sp', bold=True,
                                 color=(1.0, 0.84, 0.0, 1), size_hint_x=0.35)
        rpm_top.add_widget(self.rpm_num_lbl)

        rpm_desc = BoxLayout(orientation='vertical', size_hint_x=0.35)
        rpm_desc.add_widget(Label(text="RPM", font_size='14sp', bold=True, color=(0.8, 0.8, 0.8, 1)))
        rpm_desc.add_widget(Label(text="အင်ဂျင်လည်ပတ်နှုန်း", font_name=MM_FONT,
                                  font_size='12sp', color=(0.65, 0.65, 0.65, 1)))
        rpm_top.add_widget(rpm_desc)

        self.status_lbl = Label(text=format_mixed_text(f"Exp: {plan_txt}"), markup=True, font_name=MM_FONT,
                                font_size='11sp', color=(1.0, 0.35, 0.35, 1), size_hint_x=0.30)
        rpm_top.add_widget(self.status_lbl)
        rpm_card.add_widget(rpm_top)

        self.led_bar = RpmLedBar()
        rpm_card.add_widget(self.led_bar)
        self.add_widget(rpm_card)

        mid_grid = GridLayout(cols=3, spacing=8, size_hint_y=0.36)
        self.ect_lbl = self.create_sensor_card(mid_grid, "အင်ဂျင်အပူချိန်", "Engine Temp", "-- °C", (0.0, 0.9, 1.0, 1))
        self.iat_lbl = self.create_sensor_card(mid_grid, "လေဝင်အပူချိန်", "Intake Air Temp", "-- °C", (0.9, 0.9, 0.9, 1))
        self.map_lbl = self.create_sensor_card(mid_grid, "လေဖိအား (MAP)", "Manifold Press", "-- kPa", (0.9, 0.9, 0.9, 1))
        self.tps_lbl = self.create_sensor_card(mid_grid, "လီဗာအဖွင့် (%)", "Throttle Pos", "0.0 %", (1.0, 0.35, 0.35, 1))
        self.volt_lbl = self.create_sensor_card(mid_grid, "ဘက်ထရီ ဗို့အား", "Battery Voltage", "-- V", (0.0, 0.9, 0.46, 1))
        self.o2_lbl = self.create_sensor_card(mid_grid, "အိတ်ဇော O2 Sensor", "O2 Voltage", "-- V", (0.25, 0.65, 1.0, 1))
        self.add_widget(mid_grid)

        bot_grid = GridLayout(cols=2, spacing=8, size_hint_y=0.22)

        pulse_card = CardBox(orientation='vertical', padding=[10, 8], spacing=4)
        pulse_card.add_widget(Label(text=format_mixed_text("ဆီဖြန်းနော်ဇယ် (Injector Pulse)"), markup=True,
                                    font_name=MM_FONT, font_size='11sp', color=(0.7, 0.7, 0.7, 1)))
        self.inj_lbl = Label(text="0.00 ms", font_size='22sp', bold=True, color=(0.25, 0.65, 1.0, 1))
        pulse_card.add_widget(self.inj_lbl)

        sub_row = BoxLayout(orientation='horizontal')
        self.ign_lbl = Label(text=format_mixed_text("မီးဒီဂရီ: --°"), markup=True,
                             font_name=MM_FONT, font_size='12sp', color=(1.0, 0.6, 0.2, 1))
        self.trim_lbl = Label(text="Fuel Trim: +0.0%", font_size='12sp', color=(0.0, 0.9, 0.46, 1))
        sub_row.add_widget(self.ign_lbl)
        sub_row.add_widget(self.trim_lbl)
        pulse_card.add_widget(sub_row)
        bot_grid.add_widget(pulse_card)

        bar_card = CardBox(orientation='vertical', padding=[10, 8], spacing=6)
        self.load_txt = Label(text=format_mixed_text("အင်ဂျင်ဝန်အား (Engine Load): 0%"), markup=True,
                              font_name=MM_FONT, font_size='11sp', color=(0.0, 0.9, 0.46, 1))
        bar_card.add_widget(self.load_txt)
        self.load_bar = ProgressBar(max=100, value=0, size_hint_y=None, height=16)
        bar_card.add_widget(self.load_bar)

        self.tps_bar_txt = Label(text=format_mixed_text("လီဗာအဖွင့် (TPS Bar): 0%"), markup=True,
                                 font_name=MM_FONT, font_size='11sp', color=(1.0, 0.55, 0.0, 1))
        bar_card.add_widget(self.tps_bar_txt)
        self.tps_bar = ProgressBar(max=100, value=0, size_hint_y=None, height=16)
        bar_card.add_widget(self.tps_bar)
        bot_grid.add_widget(bar_card)

        self.add_widget(bot_grid)

        btn_row = BoxLayout(size_hint_y=0.10, spacing=10)
        self.dtc_btn = Button(text=format_mixed_text("Error Code စစ်ဆေးရန် (Scan DTC)"), markup=True,
                              font_name=MM_FONT, font_size='13sp', bold=True, background_color=(0.2, 0.24, 0.3, 1))
        self.dtc_btn.bind(on_press=self.scan_dtc)
        btn_row.add_widget(self.dtc_btn)

        self.reset_btn = Button(text=format_mixed_text("Error ဖျက်ရန် (Reset ECU)"), markup=True,
                                font_name=MM_FONT, font_size='13sp', bold=True, background_color=(0.8, 0.15, 0.15, 1))
        self.reset_btn.bind(on_press=self.clear_dtc)
        btn_row.add_widget(self.reset_btn)
        self.add_widget(btn_row)

    def create_sensor_card(self, parent, mm_title, en_title, default_val, color):
        card = CardBox(orientation='vertical', padding=[6, 6], spacing=2)
        card.add_widget(Label(text=format_mixed_text(mm_title), markup=True,
                              font_name=MM_FONT, font_size='11sp', color=(0.8, 0.8, 0.8, 1)))
        val_lbl = Label(text=default_val, font_size='22sp', bold=True, color=color)
        card.add_widget(val_lbl)
        card.add_widget(Label(text=en_title, font_size='10sp', color=(0.55, 0.55, 0.55, 1)))
        parent.add_widget(card)
        return val_lbl

    def toggle_demo(self, instance):
        if not self.is_demo:
            if self.is_connected:
                self.show_popup("သတိပေးချက်", "Bluetooth ချိတ်ဆက်ထားဆဲ ဖြစ်ပါသည်။")
                return
            self.is_demo = True
            self.demo_btn.text = format_mixed_text("Demo ပိတ်မည်")
            self.demo_btn.background_color = (0.85, 0.15, 0.15, 1)
            self.status_lbl.text = format_mixed_text("Demo စမ်းသပ်နေသည်")
            self.status_lbl.color = (1.0, 0.84, 0.0, 1)
            threading.Thread(target=self._demo_loop, daemon=True).start()
        else:
            self.is_demo = False
            self.demo_btn.text = format_mixed_text("Demo စမ်းမည်")
            self.demo_btn.background_color = (1.0, 0.55, 0.0, 1)
            self.status_lbl.text = "မချိတ်ဆက်ရသေးပါ"
            self.status_lbl.color = (1.0, 0.35, 0.35, 1)

    def _demo_loop(self):
        while self.is_demo:
            self.demo_step += 0.18
            wave = (math.sin(self.demo_step) + 1) / 2
            rpm = int(1450 + wave * 7800 + random.randint(-60, 60))
            tps = round(wave * 88.5, 1)
            ect = int(82 + wave * 14)
            iat = 32
            map_val = int(32 + wave * 64)
            volt = round(13.8 + random.uniform(-0.1, 0.2), 1)
            o2 = round(0.15 + wave * 0.72, 2)
            inj = round(2.15 + wave * 6.4, 2)
            ign = round(12.0 + wave * 24.5, 1)
            load = int(18 + wave * 72)

            data = (rpm, ect, iat, map_val, tps, volt, o2, inj, ign, load)
            Clock.schedule_once(lambda dt, d=data: self.update_ui(*d))
            time.sleep(0.15)

    def update_ui(self, rpm, ect, iat, map_val, tps, volt, o2, inj, ign, load):
        self.rpm_num_lbl.text = str(rpm)
        self.led_bar.set_rpm(rpm)
        self.ect_lbl.text = f"{ect} °C"
        self.ect_lbl.color = (1.0, 0.2, 0.2, 1) if ect > 102 else (0.0, 0.9, 1.0, 1)
        self.iat_lbl.text = f"{iat} °C"
        self.map_lbl.text = f"{map_val} kPa"
        self.tps_lbl.text = f"{tps} %"
        self.volt_lbl.text = f"{volt} V"
        self.o2_lbl.text = f"{o2} V"
        self.inj_lbl.text = f"{inj} ms"
        self.ign_lbl.text = format_mixed_text(f"မီးဒီဂရီ: {ign}°")
        self.load_txt.text = format_mixed_text(f"အင်ဂျင်ဝန်အား (Engine Load): {load}%")
        self.load_bar.value = load
        self.tps_bar_txt.text = format_mixed_text(f"လီဗာအဖွင့် (TPS Bar): {tps}%")
        self.tps_bar.value = tps

    def send_cmd(self, cmd):
        if not self.out_stream or not self.in_stream:
            return ""
        try:
            self.out_stream.write((cmd + chr(13)).encode('ascii'))
            self.out_stream.flush()
            time.sleep(0.12)
            resp = ""
            while self.in_stream.available() > 0:
                ch = chr(self.in_stream.read())
                if ch == '>':
                    break
                resp += ch
            return resp.strip()
        except Exception:
            return ""

    def toggle_connection(self, instance):
        if self.is_demo:
            self.toggle_demo(None)

        if not self.is_connected:
            self.status_lbl.text = "ချိတ်ဆက်နေသည်..."
            self.status_lbl.color = (1.0, 0.84, 0.0, 1)
            threading.Thread(target=self._bt_connect_thread, daemon=True).start()
        else:
            self.is_streaming = False
            self.is_connected = False
            try:
                if self.socket:
                    self.socket.close()
            except Exception:
                pass
            self.conn_btn.text = "ချိတ်ဆက်မည်"
            self.conn_btn.background_color = (0.15, 0.47, 1.0, 1)
            self.status_lbl.text = "မချိတ်ဆက်ရသေးပါ"
            self.status_lbl.color = (1.0, 0.35, 0.35, 1)

    def _bt_connect_thread(self):
        if not ANDROID_AVAILABLE:
            Clock.schedule_once(lambda dt: self._conn_fail("Android Bluetooth API မတွေ့ပါ!"))
            return
        try:
            adapter = BluetoothAdapter.getDefaultAdapter()
            paired = adapter.getBondedDevices().toArray()
            target = None
            for dev in paired:
                name = dev.getName().upper()
                if "OBD" in name or "ELM" in name or "V-LINK" in name:
                    target = dev
                    break
            if not target:
                Clock.schedule_once(lambda dt: self._conn_fail("ဖုန်း Settings ထဲတွင် ELM327 ကို အရင် Pair လုပ်ပါ!"))
                return

            spp_uuid = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
            self.socket = target.createRfcommSocketToServiceRecord(spp_uuid)
            self.socket.connect()
            self.in_stream = self.socket.getInputStream()
            self.out_stream = self.socket.getOutputStream()

            self.send_cmd("ATZ")
            time.sleep(0.4)
            self.send_cmd("ATE0")
            self.send_cmd("ATSP0")

            self.is_connected = True
            self.is_streaming = True
            Clock.schedule_once(lambda dt: self._conn_success(target.getName()))
            threading.Thread(target=self._live_obd_loop, daemon=True).start()
        except Exception as e:
            Clock.schedule_once(lambda dt: self._conn_fail(f"ချိတ်ဆက်မရပါ: {str(e)}"))

    def _conn_success(self, name):
        self.conn_btn.text = "ဖြုတ်မည်"
        self.conn_btn.background_color = (0.85, 0.15, 0.15, 1)
        self.status_lbl.text = format_mixed_text(f"ချိတ်ဆက်ပြီး ({name})")
        self.status_lbl.color = (0.0, 0.9, 0.46, 1)

    def _conn_fail(self, msg):
        self.status_lbl.text = "ချိတ်ဆက်မှု မအောင်မြင်ပါ"
        self.status_lbl.color = (1.0, 0.35, 0.35, 1)
        self.show_popup("ချိတ်ဆက်မှု အမှား", msg)

    def _live_obd_loop(self):
        while self.is_streaming and self.is_connected:
            try:
                rpm = self._parse_2byte(self.send_cmd("010C"), "41 0C", div=4)
                tps = round(self._parse_1byte(self.send_cmd("0111"), "41 11") * 100 / 255.0, 1)
                ect = self._parse_1byte(self.send_cmd("0105"), "41 05") - 40
                iat = self._parse_1byte(self.send_cmd("010F"), "41 0F") - 40
                map_v = self._parse_1byte(self.send_cmd("010B"), "41 0B")
                load = int(self._parse_1byte(self.send_cmd("0104"), "41 04") * 100 / 255.0)
                ign = round((self._parse_1byte(self.send_cmd("010E"), "41 0E") / 2.0) - 64, 1)
                volt_raw = self.send_cmd("ATRV").replace("V", "").strip()
                volt = float(volt_raw) if volt_raw.replace(".", "", 1).isdigit() else 0.0
                inj = round(2.0 + (load / 100.0) * 6.5, 2)

                data = (rpm, ect, iat, map_v, tps, volt, 0.45, inj, ign, load)
                Clock.schedule_once(lambda dt, d=data: self.update_ui(*d))
                time.sleep(0.15)
            except Exception:
                break

    def _parse_1byte(self, raw, header):
        try:
            parts = raw.replace(header, "").strip().split()
            return int(parts[0], 16) if parts else 0
        except Exception:
            return 0

    def _parse_2byte(self, raw, header, div=1):
        try:
            parts = raw.replace(header, "").strip().split()
            if len(parts) >= 2:
                return ((int(parts[0], 16) * 256) + int(parts[1], 16)) // div
        except Exception:
            pass
        return 0

    def scan_dtc(self, instance):
        if not self.is_connected:
            self.show_popup("အသိပေးချက်", "ဆိုင်ကယ် ECU နှင့် အရင်ချိတ်ဆက်ပါ (သို့မဟုတ် Demo မုဒ်ဖြင့် စမ်းသပ်ပါ)။")
            return
        self.is_streaming = False
        time.sleep(0.2)
        raw = self.send_cmd("03")
        brand = self.brand_spinner.text
        codes = self._decode_dtc(raw)
        if not codes:
            self.show_popup("စစ်ဆေးမှုရလဒ်", "ဆိုင်ကယ်တွင် Error Code မရှိပါ (System OK)။")
        else:
            lines = []
            for c in codes:
                desc = BRAND_DTC.get(brand, {}).get(c) or BRAND_DTC["Universal (OBD-II)"].get(c, "Unknown Fault Code")
                lines.append(f"- {c}: {desc}")
            self.show_popup("တွေ့ရှိသော Error များ", "\n".join(lines))
        self.is_streaming = True
        threading.Thread(target=self._live_obd_loop, daemon=True).start()

    def _decode_dtc(self, raw):
        codes = []
        try:
            clean = raw.replace("43", "").replace(" ", "").strip()
            pmap = {'0': 'P0', '1': 'P1', '2': 'P2', '3': 'P3', '4': 'C0', '5': 'C1'}
            for i in range(0, len(clean), 4):
                chunk = clean[i:i+4]
                if len(chunk) == 4 and chunk != "0000":
                    codes.append(pmap.get(chunk[0].upper(), 'P0') + chunk[1:])
        except Exception:
            pass
        return codes

    def clear_dtc(self, instance):
        if not self.is_connected:
            self.show_popup("အသိပေးချက်", "ဆိုင်ကယ် ECU နှင့် အရင်ချိတ်ဆက်ပါ။")
            return
        self.is_streaming = False
        time.sleep(0.2)
        self.send_cmd("04")
        self.show_popup("အောင်မြင်ပါသည်", "Error Code များနှင့် Check Engine မီးကို Reset ချပြီးပါပြီ!")
        self.is_streaming = True
        threading.Thread(target=self._live_obd_loop, daemon=True).start()

    def show_popup(self, title, msg):
        box = BoxLayout(orientation='vertical', padding=12, spacing=10)
        lbl = Label(text=format_mixed_text(msg), markup=True, font_name=MM_FONT,
                    font_size='14sp', halign='center', valign='middle')
        lbl.bind(size=lbl.setter('text_size'))
        box.add_widget(lbl)

        btn = Button(text=format_mixed_text("ပိတ်မည် (OK)"), markup=True, font_name=MM_FONT,
                     size_hint_y=None, height=42, background_color=(0.0, 0.78, 0.32, 1))
        box.add_widget(btn)

        popup = Popup(title=title, title_font=MM_FONT, content=box, size_hint=(0.85, 0.45))
        btn.bind(on_press=popup.dismiss)
        popup.open()


class MyanmarEfiV2App(App):
    def build(self):
        self.title = "Myanmar EFI Diagnostic Pro v2.0"
        self.device_id = get_device_id()
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.lic_file = os.path.join(base_dir, ".efi_license.json")

        self.root_container = BoxLayout()
        status_note = ""

        if os.path.exists(self.lic_file):
            try:
                with open(self.lic_file, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                last_seen_str = saved.get("last_seen")
                if last_seen_str:
                    last_seen = datetime.fromisoformat(last_seen_str)
                    if datetime.now() < last_seen - timedelta(minutes=10):
                        status_note = "ဖုန်းနာရီ အချိန်မှားယွင်းနေပါသည်။"
                    else:
                        valid, msg, info = verify_license_key(self.device_id, saved.get("name", ""), saved.get("key", ""))
                        if valid:
                            saved["last_seen"] = datetime.now().isoformat()
                            with open(self.lic_file, "w", encoding="utf-8") as fw:
                                json.dump(saved, fw)
                            self.root_container.add_widget(MyanmarSmartEfiMobile(saved["name"], info))
                            return self.root_container
                        else:
                            status_note = msg
            except Exception:
                pass

        self.root_container.add_widget(ActivationScreen(self.device_id, self.unlock_app, status_note))
        return self.root_container

    def unlock_app(self, name, key, info):
        try:
            data = {
                "name": name,
                "key": key,
                "last_seen": datetime.now().isoformat()
            }
            with open(self.lic_file, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass
        self.root_container.clear_widgets()
        self.root_container.add_widget(MyanmarSmartEfiMobile(name, info))


if __name__ == "__main__":
    MyanmarEfiV2App().run()
