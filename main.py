# -*- coding: utf-8 -*-
import japanize_kivy  # 日本語フォント自動適用
import cv2
import numpy as np
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.image import Image as KivyImage
from kivy.uix.textinput import TextInput
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.graphics.texture import Texture
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.config import Config
from kivy.uix.widget import Widget
from plyer import filechooser  # PC/Android 両対応のファイル選択

# マルチタッチ誤作動防止
Config.set('input', 'mouse', 'mouse,multitouch_on_demand')


# =====================
# UIコンポーネント（見た目は以前のまま）
# =====================
class Card(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = 'vertical'
        self.padding = [16, 16, 16, 16]
        self.spacing = 12
        with self.canvas.before:
            Color(0.99, 0.99, 0.99, 1)  # surface
            self.rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[12])
        self.bind(pos=self._u, size=self._u)

    def _u(self, *a):
        self.rect.pos = self.pos
        self.rect.size = self.size


class ModernButton(Button):
    def __init__(self, btn_type='primary', icon_text='', **kwargs):
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.height = 44
        self.font_size = 14
        self.bold = True
        if icon_text:
            self.text = f'{icon_text} {self.text}'
        self.background_normal = ''
        self.background_down = ''
        if btn_type == 'primary':
            self.background_color = (0.13, 0.5, 0.55, 1)
            self.color = (1, 1, 1, 1)
        else:
            self.background_color = (0.37, 0.32, 0.25, 0.12)
            self.color = (0.07, 0.2, 0.23, 1)


class StatusBadge(Label):
    def __init__(self, status='info', **kwargs):
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.height = 32
        self.font_size = 12
        self.bold = True
        self.halign = 'center'
        self.valign = 'middle'
        with self.canvas.before:
            if status == 'pass':
                Color(0.13, 0.5, 0.55, 0.15)
            elif status == 'fail':
                Color(0.75, 0.08, 0.18, 0.15)
            else:
                Color(0.38, 0.42, 0.44, 0.15)
            self.rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[16])
        if status == 'pass':
            self.color = (0.13, 0.5, 0.55, 1)
        elif status == 'fail':
            self.color = (0.75, 0.08, 0.18, 1)
        else:
            self.color = (0.38, 0.42, 0.44, 1)
        self.bind(pos=self._u, size=self._u)
        self.bind(size=self.setter('text_size'))

    def _u(self, *a):
        self.rect.pos = self.pos
        self.rect.size = self.size


# =====================
# メインアプリ
# =====================
class ColorAreaCalculatorApp(App):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # 画像・状態
        self.image = None
        self.original_image = None
        self.display_image = None
        self.image_loaded = False

        # スケール（1cmのピクセル数）
        self.pixels_per_cm = 0.0
        self.calibration_points = []  # 2点
        self.is_calibrated = False
        self.is_calibration_mode = False

        # 範囲選択
        self.selection_points = []  # 2点

        # マスク・測定
        self.mask_enabled = False
        self.color_mask = None
        self.measured_area_mm2 = None
        self.cutoff_value = 20.0  # mm²

        # HSV（必要に応じて将来スライダー化）
        self.hsv_lower = np.array([0, 62, 139])
        self.hsv_upper = np.array([255, 255, 255])

    # =====================
    # UI構築（カード2カラムのまま）
    # =====================
    def build(self):
        self.title = "血流面積測定"

        main_layout = BoxLayout(orientation='vertical', padding=24, spacing=24)
        # 背景
        with main_layout.canvas.before:
            Color(0.99, 0.99, 0.98, 1)
            self.bg_rect = RoundedRectangle(pos=main_layout.pos, size=main_layout.size)
        main_layout.bind(pos=lambda *_: self._update_bg(main_layout),
                         size=lambda *_: self._update_bg(main_layout))

        # ヘッダー
        header = BoxLayout(orientation='vertical', size_hint_y=None, height=70, spacing=6)
        title = Label(text='血流面積測定', font_size=24, bold=True,
                      color=(0.07, 0.2, 0.23, 1),
                      halign='left', valign='bottom', size_hint_y=None, height=28)
        title.bind(size=title.setter('text_size'))
        subtitle = Label(text='血流面積を測定・評価します', font_size=16,
                         color=(0.38, 0.42, 0.44, 1),
                         halign='left', valign='top', size_hint_y=None, height=20)
        subtitle.bind(size=subtitle.setter('text_size'))
        header.add_widget(title); header.add_widget(subtitle)
        main_layout.add_widget(header)

        # コンテンツ 2カラム
        content = BoxLayout(orientation='horizontal', spacing=24)

        # 左カラム：画像カード + 操作ボタン
        left = BoxLayout(orientation='vertical', spacing=16, size_hint_x=1.0)

        image_card = Card()
        image_container = FloatLayout(size_hint=(1, 1))
        with image_container.canvas.before:
            Color(0.37, 0.32, 0.25, 0.12)
            self.image_border_rect = RoundedRectangle(pos=image_container.pos, size=image_container.size, radius=[10])
        image_container.bind(pos=lambda *_: self._update_rect(image_container, 'image'),
                             size=lambda *_: self._update_rect(image_container, 'image'))

        self.image_widget = KivyImage(size_hint=(1, 1), allow_stretch=True, keep_ratio=True,
                                      pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.image_widget.bind(on_touch_down=self.on_image_touch)
        image_container.add_widget(self.image_widget)

        self.placeholder_label = Label(text='\n\n画像を読み込んでください', font_size=16,
                                       color=(0.38, 0.42, 0.44, 0.5),
                                       halign='center', valign='middle',
                                       size_hint=(1, 1), pos_hint={'center_x': 0.5, 'center_y': 0.5})
        self.placeholder_label.bind(size=self.placeholder_label.setter('text_size'))
        image_container.add_widget(self.placeholder_label)

        image_card.add_widget(image_container)
        left.add_widget(image_card)

        controls = BoxLayout(orientation='horizontal', spacing=12, size_hint_y=None, height=44)
        self.load_btn = ModernButton(text='画像読み込み', btn_type='primary', icon_text='[+]')
        self.load_btn.bind(on_press=self.load_image)
        self.calibrate_btn = ModernButton(text='スケール設定', btn_type='secondary', icon_text='[-]', disabled=True)
        self.calibrate_btn.bind(on_press=self.start_calibration)
        self.select_btn = ModernButton(text='範囲指定', btn_type='secondary', icon_text='[□]', disabled=True)
        self.select_btn.bind(on_press=self.start_selection)
        self.mask_toggle_btn = ModernButton(text='マスク表示: OFF', btn_type='secondary', icon_text='[◉]', disabled=True)
        self.mask_toggle_btn.bind(on_press=self.toggle_mask)
        for b in [self.load_btn, self.calibrate_btn, self.select_btn, self.mask_toggle_btn]:
            controls.add_widget(b)
        left.add_widget(controls)

        # 右カラム：結果カード + 設定カード
        right = BoxLayout(orientation='vertical', spacing=16, size_hint_x=0.35)

        result_card = Card()
        rt = Label(text='測定結果', font_size=24, bold=True,
                   color=(0.07, 0.2, 0.23, 1),
                   size_hint_y=None, height=24, halign='left', valign='middle')
        rt.bind(size=rt.setter('text_size')); result_card.add_widget(rt)

        lbl_area = Label(text='血流面積', font_size=18,
                         color=(0.38, 0.42, 0.44, 1),
                         size_hint_y=None, height=20, halign='left', valign='middle')
        lbl_area.bind(size=lbl_area.setter('text_size')); result_card.add_widget(lbl_area)

        self.area_value = Label(text='--', font_size=34, bold=True,
                                color=(0.07, 0.2, 0.23, 1),
                                size_hint_y=None, height=40, halign='left', valign='middle')
        self.area_value.bind(size=self.area_value.setter('text_size'))
        area_row = BoxLayout(orientation='horizontal', size_hint_y=None, height=40)
        area_row.add_widget(self.area_value)
        unit = Label(text='mm²', font_size=16, color=(0.38, 0.42, 0.44, 1),
                     size_hint_x=None, width=50, halign='left', valign='bottom')
        unit.bind(size=unit.setter('text_size'))
        area_row.add_widget(unit)
        result_card.add_widget(area_row)

        divider = Widget(size_hint_y=None, height=1)
        with divider.canvas:
            Color(0.37, 0.32, 0.25, 0.2)
            self.divider_line = Line(points=[0, 0, 100, 0], width=1)
        divider.bind(pos=lambda *_: self._update_divider(divider),
                     size=lambda *_: self._update_divider(divider))
        result_card.add_widget(divider)

        lb_cut = Label(text='カットオフ値', font_size=13, color=(0.38, 0.42, 0.44, 1),
                       size_hint_y=None, height=20, halign='left', valign='middle')
        lb_cut.bind(size=lb_cut.setter('text_size')); result_card.add_widget(lb_cut)

        self.cutoff_value_label = Label(text=f'{self.cutoff_value:.1f}', font_size=34, bold=True,
                                        color=(0.07, 0.2, 0.23, 1),
                                        size_hint_y=None, height=40, halign='left', valign='middle')
        self.cutoff_value_label.bind(size=self.cutoff_value_label.setter('text_size'))
        cut_row = BoxLayout(orientation='horizontal', size_hint_y=None, height=40)
        cut_row.add_widget(self.cutoff_value_label)
        cut_unit = Label(text='mm²', font_size=16, color=(0.38, 0.42, 0.44, 1),
                         size_hint_x=None, width=50, halign='left', valign='bottom')
        cut_unit.bind(size=cut_unit.setter('text_size'))
        cut_row.add_widget(cut_unit)
        result_card.add_widget(cut_row)

        self.status_badge = BoxLayout(size_hint_y=None, height=32)
        result_card.add_widget(self.status_badge)

        right.add_widget(result_card)

        settings_card = Card()
        st = Label(text='設定', font_size=25, bold=True,
                   color=(0.07, 0.2, 0.23, 1),
                   size_hint_y=None, height=24, halign='left', valign='middle')
        st.bind(size=st.setter('text_size')); settings_card.add_widget(st)

        lb_input = Label(text='カットオフ値 (mm²)', font_size=16,
                         color=(0.07, 0.2, 0.23, 1),
                         size_hint_y=None, height=20, halign='left', valign='middle')
        lb_input.bind(size=lb_input.setter('text_size')); settings_card.add_widget(lb_input)

        self.cutoff_input = TextInput(text=f'{self.cutoff_value:.1f}',
                                      multiline=False, size_hint_y=None, height=44, font_size=18,
                                      input_filter='float',
                                      background_color=(0.99, 0.99, 0.98, 1),
                                      foreground_color=(0.07, 0.2, 0.23, 1))
        self.cutoff_input.bind(text=self.on_cutoff_change)
        settings_card.add_widget(self.cutoff_input)

        self.calibration_status = Label(text='スケール設定未実施', font_size=18,
                                        color=(0.38, 0.42, 0.44, 1),
                                        size_hint_y=None, height=120, halign='left', valign='middle')
        self.calibration_status.bind(size=self.calibration_status.setter('text_size'))

        status_box = BoxLayout(size_hint_y=None, height=120, padding=[12, 8])
        with status_box.canvas.before:
            Color(0.37, 0.32, 0.25, 0.12)
            self.status_rect = RoundedRectangle(pos=status_box.pos, size=status_box.size, radius=[8])
        status_box.bind(pos=lambda *_: self._update_status(status_box),
                        size=lambda *_: self._update_status(status_box))
        status_box.add_widget(self.calibration_status)
        settings_card.add_widget(status_box)

        right.add_widget(settings_card)

        content.add_widget(left)
        content.add_widget(right)
        main_layout.add_widget(content)
        return main_layout

    # ===== 背景等の描画更新 =====
    def _update_bg(self, w):
        self.bg_rect.pos = w.pos; self.bg_rect.size = w.size

    def _update_rect(self, w, kind):
        if kind == 'image':
            self.image_border_rect.pos = w.pos
            self.image_border_rect.size = w.size

    def _update_divider(self, div):
        self.divider_line.points = [div.x, div.y, div.x + div.width, div.y]

    def _update_status(self, box):
        self.status_rect.pos = box.pos
        self.status_rect.size = box.size

    # ===== メッセージ表示 =====
    def show_error(self, message):
        self.calibration_status.text = f'エラー: {message}'
        self.calibration_status.color = (0.75, 0.08, 0.18, 1)

    def show_normal_message(self, message):
        self.calibration_status.text = message
        self.calibration_status.color = (0.38, 0.42, 0.44, 1)

    def on_cutoff_change(self, instance, value):
        try:
            if value.strip() == '':
                return
            self.cutoff_value = float(value)
            self.cutoff_value_label.text = f'{self.cutoff_value:.1f}'
            self._update_status_badge()
        except ValueError:
            # 入力途中は無視
            pass

    # =====================
    # 画像読み込み（PC/Android）… 落ちない版
    # =====================
    def load_image(self, instance):
        try:
            paths = filechooser.open_file(title="画像を選択", filters=[("Images", "*.jpg;*.jpeg;*.png")])
            if not paths:
                self.show_error('画像が選択されませんでした'); return
            path = paths[0]

            # 日本語名対応：imdecode + np.fromfile（失敗時はimread）
            try:
                img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
            except Exception:
                img = cv2.imread(path)
            if img is None:
                self.show_error('画像の読み込みに失敗しました（破損/非対応形式）'); return

            # 高解像度は縮小（短辺最大1600px）
            h, w = img.shape[:2]
            max_size = 1600
            scale = max(h, w) / max_size if max(h, w) > max_size else 1
            if scale > 1:
                img = cv2.resize(img, (int(w/scale), int(h/scale)))
                self.show_normal_message(f'画像を縮小して読み込みました ({img.shape[1]}×{img.shape[0]} px)')

            # 登録
            self.image = img
            self.original_image = img.copy()
            self.display_image = img.copy()
            self.image_loaded = True

            if self.placeholder_label.parent:
                self.placeholder_label.parent.remove_widget(self.placeholder_label)

            # 状態リセット
            self.calibration_points.clear()
            self.selection_points.clear()
            self.is_calibrated = False
            self.is_calibration_mode = False
            self.mask_enabled = False
            self.color_mask = None
            self.measured_area_mm2 = None
            self.area_value.text = '--'
            self.status_badge.clear_widgets()

            self.update_image_display()
            self.calibrate_btn.disabled = False
            self.select_btn.disabled = True
            self.mask_toggle_btn.disabled = True
            self.mask_toggle_btn.text = 'マスク表示: OFF'
            self.show_normal_message('画像読み込み完了。次にスケール(1cm)を設定してください')

        except Exception as e:
            import traceback
            traceback.print_exc()
            self.show_error(f'画像選択中にエラー: {e}')

    # =====================
    # 画像テクスチャ更新
    # =====================
    def update_image_display(self):
        if self.display_image is None:
            return
        img_rgb = cv2.cvtColor(self.display_image, cv2.COLOR_BGR2RGB)
        img_rgb = cv2.flip(img_rgb, 0)
        texture = Texture.create(size=(img_rgb.shape[1], img_rgb.shape[0]), colorfmt='rgb')
        texture.blit_buffer(img_rgb.tobytes(), colorfmt='rgb', bufferfmt='ubyte')
        self.image_widget.texture = texture

    # =====================
    # スケール設定（縦方向に1cmの2点をクリック）
    # =====================
    def start_calibration(self, instance):
        if not self.image_loaded:
            self.show_error('先に画像を読み込んでください'); return
        self.calibration_points.clear()
        self.selection_points.clear()
        self.is_calibration_mode = True
        self.is_calibrated = False
        self.mask_enabled = False
        self.color_mask = None
        self.measured_area_mm2 = None
        self.area_value.text = '--'
        self.status_badge.clear_widgets()
        self.mask_toggle_btn.disabled = True
        self.mask_toggle_btn.text = 'マスク表示: OFF'
        self.display_image = self.original_image.copy()
        self.update_image_display()
        self.show_normal_message('1cmに相当する2点をY軸方向にクリックしてください')

    def add_calibration_point(self, pt):
        self.calibration_points.append(pt)
        self.display_image = self.original_image.copy()
        for p in self.calibration_points:
            cv2.circle(self.display_image, p, 5, (255, 0, 0), -1)
        self.update_image_display()
        if len(self.calibration_points) == 2:
            self._complete_calibration()
        elif len(self.calibration_points) > 2:
            self.calibration_points = [pt]
            self.show_normal_message('リセット: 再度2点をクリックしてください')
        else:
            self.show_normal_message('点1設定完了（1/2） もう1点クリック')

    def _complete_calibration(self):
        (x1, y1), (x2, y2) = self.calibration_points
        pixel_distance = abs(y2 - y1)
        if pixel_distance == 0:
            self.show_error('異なるY座標を選択してください')
            self.calibration_points.clear()
            self.display_image = self.original_image.copy()
            self.update_image_display()
            return
        self.pixels_per_cm = float(pixel_distance)  # px/cm
        x_avg = (x1 + x2) // 2
        self.display_image = self.original_image.copy()
        cv2.line(self.display_image, (x_avg, y1), (x_avg, y2), (255, 0, 0), 3)
        cv2.circle(self.display_image, (x_avg, y1), 5, (255, 0, 0), -1)
        cv2.circle(self.display_image, (x_avg, y2), 5, (255, 0, 0), -1)
        self.update_image_display()
        self.is_calibrated = True
        self.is_calibration_mode = False
        self.select_btn.disabled = False
        self.show_normal_message(f'スケール設定完了 ({self.pixels_per_cm:.2f} px/cm)。次に範囲指定を行ってください')

    # =====================
    # 範囲指定（矩形対角2点）
    # =====================
    def start_selection(self, instance):
        if not self.image_loaded:
            self.show_error('先に画像を読み込んでください'); return
        if not self.is_calibrated:
            self.show_error('先にスケール設定を完了してください'); return
        self.selection_points.clear()
        self.measured_area_mm2 = None
        self.area_value.text = '--'
        self.status_badge.clear_widgets()
        self.mask_enabled = False
        self.color_mask = None
        self.mask_toggle_btn.disabled = True
        self.mask_toggle_btn.text = 'マスク表示: OFF'

        # キャリブレーション線を残す
        self.display_image = self.original_image.copy()
        (x1, y1), (x2, y2) = self.calibration_points
        x_avg = (x1 + x2) // 2
        cv2.line(self.display_image, (x_avg, y1), (x_avg, y2), (255, 0, 0), 3)
        self.update_image_display()
        self.show_normal_message('測定したい矩形の対角2点をクリックしてください')

    def add_selection_point(self, pt):
        self.selection_points.append(pt)
        self._redraw_current_view()
        if len(self.selection_points) == 2:
            self._calculate_area()
        elif len(self.selection_points) > 2:
            self.selection_points = [pt]
            self.measured_area_mm2 = None
            self.area_value.text = '--'
            self.status_badge.clear_widgets()
            self.mask_enabled = False
            self.color_mask = None
            self.mask_toggle_btn.disabled = True
            self.mask_toggle_btn.text = 'マスク表示: OFF'
            self._redraw_current_view()
            self.show_normal_message('リセット: 再度2点をクリックしてください')
        else:
            self.show_normal_message('点1設定完了（1/2） もう1点クリック')

    # =====================
    # 面積計算（HSV→mm²）
    # =====================
    def _calculate_area(self):
        (x1, y1), (x2, y2) = self.selection_points
        x_min, x_max = min(x1, x2), max(x1, x2)
        y_min, y_max = min(y1, y2), max(y1, y2)
        if x_min == x_max or y_min == y_max:
            self.show_error('選択範囲が無効です（幅または高さが0）')
            self.selection_points.clear()
            self._redraw_current_view()
            return

        roi = self.original_image[y_min:y_max, x_min:x_max]
        if roi.size == 0:
            self.show_error('選択範囲が無効です')
            self.selection_points.clear()
            self._redraw_current_view()
            return

        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.hsv_lower, self.hsv_upper)
        self.color_mask = mask

        colored_pixels = int(np.sum(mask > 0))
        pixel_area_cm2 = 1.0 / (self.pixels_per_cm ** 2)  # 1pxあたりのcm²
        area_mm2 = colored_pixels * pixel_area_cm2 * 100.0  # cm²→mm²（×100）

        self.measured_area_mm2 = float(area_mm2)
        self.area_value.text = f'{area_mm2:.2f}'
        self.show_normal_message(f'測定完了: {colored_pixels} px / {area_mm2:.2f} mm²')

        self.mask_toggle_btn.disabled = False
        self._update_status_badge()
        self._redraw_current_view()

    # =====================
    # マスク表示切替 & 再描画
    # =====================
    def toggle_mask(self, instance):
        if self.color_mask is None:
            self.show_error('先に範囲指定と測定を完了してください'); return
        self.mask_enabled = not self.mask_enabled
        self.mask_toggle_btn.text = 'マスク表示: ON' if self.mask_enabled else 'マスク表示: OFF'
        self._redraw_current_view()

    def _redraw_current_view(self):
        if self.original_image is None:
            return
        self.display_image = self.original_image.copy()

        # マスク合成
        if self.mask_enabled and self.color_mask is not None and len(self.selection_points) == 2:
            (x1, y1), (x2, y2) = self.selection_points
            x_min, x_max = min(x1, x2), max(x1, x2)
            y_min, y_max = min(y1, y2), max(y1, y2)
            roi = self.display_image[y_min:y_max, x_min:x_max]
            red = roi.copy()
            red[self.color_mask > 0] = [0, 0, 255]  # BGR赤
            blended = cv2.addWeighted(roi, 0.5, red, 0.5, 0)
            self.display_image[y_min:y_max, x_min:x_max] = blended

        # キャリブレーション線
        if self.is_calibrated and len(self.calibration_points) == 2:
            (cx1, cy1), (cx2, cy2) = self.calibration_points
            x_avg = (cx1 + cx2) // 2
            cv2.line(self.display_image, (x_avg, cy1), (x_avg, cy2), (255, 0, 0), 3)

        # 選択点・矩形
        for pt in self.selection_points:
            cv2.circle(self.display_image, pt, 5, (0, 0, 255), -1)
        if len(self.selection_points) == 2:
            cv2.rectangle(self.display_image, self.selection_points[0], self.selection_points[1], (0, 255, 0), 3)

        self.update_image_display()

    def _update_status_badge(self):
        self.status_badge.clear_widgets()
        if self.measured_area_mm2 is None:
            return
        if self.measured_area_mm2 < self.cutoff_value:
            self.status_badge.add_widget(StatusBadge(text='カットオフ値未満です', status='fail'))
        else:
            self.status_badge.add_widget(StatusBadge(text='カットオフ値以上です', status='pass'))

    # =====================
    # 画像タッチ処理（座標変換）
    # =====================
    def on_image_touch(self, instance, touch):
        if not instance.collide_point(*touch.pos):
            return False
        if not self.image_loaded:
            self.show_error('先に画像を読み込んでください'); return False

        pt = self._to_image_coords(touch.pos)
        if pt is None:
            return False

        if self.is_calibration_mode:
            self.add_calibration_point(pt)
        elif self.is_calibrated:
            self.add_selection_point(pt)
        else:
            self.show_error('「スケール設定」を先に開始してください')
        return True

    def _to_image_coords(self, touch_pos):
        if self.image is None or not self.image_widget.texture:
            return None
        img_h, img_w = self.image.shape[:2]
        w_x, w_y = self.image_widget.x, self.image_widget.y
        w_w, w_h = self.image_widget.width, self.image_widget.height
        local_x = touch_pos[0] - w_x
        local_y = touch_pos[1] - w_y

        img_aspect = img_w / img_h
        widget_aspect = w_w / w_h
        if img_aspect > widget_aspect:
            disp_w = w_w
            disp_h = w_w / img_aspect
            off_x = 0
            off_y = (w_h - disp_h) / 2
        else:
            disp_h = w_h
            disp_w = w_h * img_aspect
            off_x = (w_w - disp_w) / 2
            off_y = 0

        if local_x < off_x or local_x > off_x + disp_w or local_y < off_y or local_y > off_y + disp_h:
            return None

        nx = (local_x - off_x) / disp_w
        ny = (local_y - off_y) / disp_h
        img_x = int(nx * img_w)
        img_y = int((1.0 - ny) * img_h)
        img_x = max(0, min(img_x, img_w - 1))
        img_y = max(0, min(img_y, img_h - 1))
        return (img_x, img_y)


if __name__ == '__main__':
    ColorAreaCalculatorApp().run()
