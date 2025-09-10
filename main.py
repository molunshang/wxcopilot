import psutil
import tkinter as tk
from tkinter import messagebox
import threading
import time
import win32gui
import win32api
import win32con
from chatCopilot import *

# ======================
# Model: 数据层
# ======================


class ListModel:
    def __init__(self):
        self.items = []  # 初始数据

    def get_all_items(self):
        return self.items

    def add_item(self, item_text):
        if item_text and item_text.strip():
            self.items.append(item_text.strip())

    def remove_selected_items(self, indices):
        # 注意：要从大到小删除，避免索引错乱
        for i in sorted(indices, reverse=True):
            if 0 <= i < len(self.items):
                self.items.pop(i)

# ======================
# ViewModel: 业务逻辑层
# ======================


class MainViewModel:
    def __init__(self, model):
        self.model = model

    def get_all_list_items(self):
        return self.model.get_all_items()

    def add_new_item(self, new_item_text):
        self.model.add_item(new_item_text)

    def remove_items_at_indices(self, indices):
        self.model.remove_selected_items(indices)

    def get_selected_items_and_input(self, selected_indices, input_text):
        selected = [self.model.get_all_items()[i]
                    for i in selected_indices] if selected_indices else []
        return {
            "selected_items": selected,
            "input_text": input_text
        }

# ======================
# View: 界面层 (Tkinter)
# ======================


class MainView:
    def __init__(self, root, viewmodel):
        self.root = root
        self.viewmodel = viewmodel
        self.chatCopilot = None
        self.lock = threading.Lock()

        self.root.title("微信群发消息助手")
        self.root.geometry("700x500")
        self.flags = [0, 0]

        # ========== 左侧：列表区域 ==========
        frame_left = tk.Frame(root)
        frame_left.pack(side=tk.LEFT, fill=tk.BOTH,
                        expand=True, padx=10, pady=10)

        tk.Label(frame_left, text="📋 对话列表：").pack(anchor=tk.W)

        self.listbox = tk.Listbox(
            frame_left, selectmode=tk.EXTENDED, height=12)
        self.listbox.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # 滚动条
        scrollbar = tk.Scrollbar(frame_left, orient=tk.VERTICAL, command=self.listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.listbox.config(yscrollcommand=scrollbar.set)

        btn_frame_left = tk.Frame(frame_left)
        btn_frame_left.pack(fill=tk.X, pady=5)

        # ========== 右侧：输入 + 按钮区域 ==========
        frame_right = tk.Frame(root)
        frame_right.pack(side=tk.RIGHT, fill=tk.Y, padx=10, pady=10)

        tk.Label(frame_right, text="✏️ 输入内容：").pack(anchor=tk.W)

        self.entry_input = tk.Text(frame_right, width=30)
        self.entry_input.pack(fill=tk.X, pady=5)

        self.button_action = tk.Button(
            frame_right,
            text="发送",
            command=self.on_get_selection,
            state=tk.DISABLED  # 初始状态：按钮不可用
        )
        self.button_action.pack(pady=10)
        
        self.button_session = tk.Button(
            frame_right,
            text="刷新对话列表",
            command=self.on_refresh_sessions,
            state=tk.DISABLED  # 初始状态：按钮不可用
        )
        self.button_session.pack(pady=10)

        # ========== 提示信息区域 ==========
        self.label_status = tk.Label(
            frame_right, text="⚠️ 微信未启动，当前功能不可用", fg="red")
        self.label_status.pack(pady=5)

        # ========== 启动后台检测线程 ==========
        self.start_background_checker()
        # ========== 启动跟随 ==========
        self.refresh_rate = int(1000/get_screen_refresh_rate())
        self.root.after(0, self.update_follower_position)

    def refresh_listbox(self):
        self.listbox.delete(0, tk.END)
        for item in self.viewmodel.get_all_list_items():
            self.listbox.insert(tk.END, item)

    def on_get_selection(self):
        selected_indices = self.listbox.curselection()
        input_text = self.entry_input.get('1.0', 'end-1c')

        result = self.viewmodel.get_selected_items_and_input(
            selected_indices, input_text)

        selected_items = result["selected_items"]
        input_content = result["input_text"]

        if not selected_items or not input_content.strip():
            messagebox.showwarning("⚠️ 警告", "请至少选择一项并输入内容！")
            return
        self.button_action.config(state=tk.DISABLED)
        self.button_session.config(state=tk.DISABLED)
        def send_messages():
            r = random.Random()            
            for idx, item in enumerate(selected_items):
                self.chatCopilot.SendMsg(msg=input_content, who=item)
                if idx != len(selected_items) - 1:
                    time.sleep(r.randint(1, 5))
            # 回到主线程更新UI
            self.root.after(0, on_finish)

        def on_finish():
            self.listbox.selection_clear(0, tk.END)
            self.entry_input.delete('1.0', tk.END)
            messagebox.showinfo("✅ 完成", "消息发送完成！")
            self.button_action.config(state=tk.NORMAL)
            self.button_session.config(state=tk.NORMAL)

        threading.Thread(target=send_messages, daemon=True).start()
            
    def on_refresh_sessions(self):
        if self.chatCopilot is None:
            messagebox.showwarning("⚠️ 警告", "微信未启动或未登录！")
            return
        self.chatCopilot.clearSessions()
        sessions = self.chatCopilot.getSessions()
        names = [s.name for s in sessions]
        self.viewmodel.model.items = names
        self.refresh_listbox()

    # 🔒 后台检测线程相关方法

    def start_background_checker(self):
        """启动一个后台线程，定期检测条件，并更新按钮状态和提示"""

        def background_check():
            while True:
                # 🟢 在后台线程中，我们只调度一个主线程任务，去执行检测
                condition_met = is_wechat_running()
                # ✅ 更新按钮状态
                if condition_met:
                    if self.chatCopilot is None:
                        try:
                            self.chatCopilot = ChatCopilot()
                        except Exception as e:
                            self.label_status.config(
                                text=f"⚠️ 微信未启动或登录异常: {e}", fg="red")
                            return
                    else:
                        return
                    sessions = self.chatCopilot.getSessions()
                    names = [s.name for s in sessions]
                    self.viewmodel.model.items = names
                    self.root.after(0, self.enable_buttons)                    
                else:
                    self.chatCopilot = None
                    self.viewmodel.model.items = []
                    self.root.after(0, self.disable_buttons)                    
                time.sleep(3)

        # 启动后台线程
        thread = threading.Thread(target=background_check, daemon=True)
        thread.start()
    
    def enable_buttons(self):
        self.button_action.config(state=tk.NORMAL)
        self.button_session.config(state=tk.NORMAL)
        self.label_status.config(text="✅ 发送消息", fg="green")                    
        self.refresh_listbox()
    
    def disable_buttons(self):
        self.button_action.config(state=tk.DISABLED)
        self.button_session.config(state=tk.DISABLED)
        self.label_status.config(text="⚠️ 微信未启动", fg="red")                    
        self.refresh_listbox()

    # 获取目标窗口位置
    def get_target_rect(self):
        if self.chatCopilot is not None and self.chatCopilot.getHwnd():
            try:
                rect = win32gui.GetWindowRect(self.chatCopilot.getHwnd())
                return rect
            except:
                return None
        return None

    def update_follower_position(self):
        rect = self.get_target_rect()
        if rect:
            l, t, r, b = rect

            # 我的小工具窗口尺寸
            follower_w = self.root.winfo_width()
            follower_h = self.root.winfo_height()

            new_left = r
            new_top = t
            # 设置我的窗口位置
            geo = f"{follower_w}x{follower_h}+{new_left}+{new_top}"
            self.root.geometry(geo)
        self.root.after(self.refresh_rate, self.update_follower_position)


def is_wechat_running():
    for proc in psutil.process_iter(['name']):
        try:
            if proc.info['name'] and proc.info['name'].lower() == 'wechat.exe':
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return False


def get_screen_refresh_rate():
    # 获取默认显示设备（通常是主屏幕）
    device = win32api.EnumDisplayDevices(None, 0)
    # 获取当前显示模式
    mode = win32api.EnumDisplaySettings(
        device.DeviceName, win32con.ENUM_CURRENT_SETTINGS)
    # 刷新率 = Frequency (单位：Hz)
    refresh_rate_hz = mode.DisplayFrequency
    return refresh_rate_hz


def main():
    global view

    root = tk.Tk()

    # 创建 Model
    model = ListModel()

    # 创建 ViewModel，注入 Model
    viewmodel = MainViewModel(model)

    # 创建 View，注入 ViewModel
    view = MainView(root, viewmodel)

    root.mainloop()


if __name__ == "__main__":
    main()
