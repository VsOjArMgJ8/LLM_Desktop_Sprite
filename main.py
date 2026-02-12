"""
桌面精灵 - 基于Ollama本地大模型的桌面聊天助手
核心功能：悬浮置顶窗口、调用Ollama API、流式回复
"""
import sys
import json
import requests
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QTextEdit, QLabel, QSizePolicy
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QPoint
from PyQt6.QtGui import QCursor, QFont

# ===================== 配置项 =====================
OLLAMA_API_URL = "http://localhost:11434/api/chat"
DEFAULT_MODEL = "llama3"  # 替换为你本地已下载的模型名（如qwen:7b、gemma:2b）
WINDOW_WIDTH = 400        # 窗口宽度
WINDOW_HEIGHT = 500       # 窗口高度
# ==================================================

class OllamaWorker(QThread):
    """Ollama API调用线程（避免UI卡顿）"""
    reply_signal = pyqtSignal(str)  # 发送实时回复内容
    error_signal = pyqtSignal(str)  # 发送错误信息

    def __init__(self, prompt, model=DEFAULT_MODEL):
        super().__init__()
        self.prompt = prompt
        self.model = model

    def run(self):
        """核心逻辑：调用Ollama Chat API并处理流式响应"""
        try:
            # 构建请求参数
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": self.prompt}],
                "stream": True  # 开启流式输出
            }

            # 发送POST请求
            response = requests.post(
                OLLAMA_API_URL,
                json=payload,
                stream=True,
                timeout=60  # 超时时间60秒
            )
            response.raise_for_status()  # 抛出HTTP状态码异常

            # 解析流式响应
            full_reply = ""
            for line in response.iter_lines():
                if not line:
                    continue
                
                # 解析单行JSON数据
                line_data = json.loads(line.decode('utf-8'))
                # 拼接回复内容
                if "message" in line_data and "content" in line_data["message"]:
                    full_reply += line_data["message"]["content"]
                    self.reply_signal.emit(full_reply)  # 实时发送更新
                # 检测是否结束
                if line_data.get("done", False):
                    break

        except requests.exceptions.ConnectionError:
            self.error_signal.emit(
                "❌ 连接失败！请检查：\n1. Ollama是否已启动\n2. 端口11434是否被占用"
            )
        except requests.exceptions.Timeout:
            self.error_signal.emit("❌ 请求超时！模型响应过慢，请稍后再试")
        except Exception as e:
            self.error_signal.emit(f"❌ 未知错误：{str(e)}")

class DesktopSprite(QWidget):
    """桌面精灵主窗口"""
    def __init__(self):
        super().__init__()
        self.drag_position = QPoint()  # 拖动窗口的坐标缓存
        self.init_ui()  # 初始化界面

    def init_ui(self):
        """初始化窗口和控件"""
        # 窗口基础设置
        self.setWindowTitle("桌面精灵 - Ollama本地模型")
        self.setFixedSize(WINDOW_WIDTH, WINDOW_HEIGHT)
        # 窗口样式：无边框、置顶、工具窗口（无任务栏图标）
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )

        # 样式表（美化界面）
        self.setStyleSheet("""
            QWidget {
                background-color: #f5f7fa;
                border-radius: 12px;
            }
            QTextEdit {
                border: 1px solid #e0e6ed;
                border-radius: 8px;
                padding: 10px;
                font-size: 13px;
                background-color: white;
                font-family: "Microsoft YaHei", "PingFang SC";
            }
            QLineEdit {
                border: 1px solid #e0e6ed;
                border-radius: 8px;
                padding: 10px;
                font-size: 13px;
                background-color: white;
                font-family: "Microsoft YaHei", "PingFang SC";
            }
            QPushButton {
                background-color: #4285f4;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 20px;
                font-size: 13px;
                font-family: "Microsoft YaHei", "PingFang SC";
            }
            QPushButton:hover {
                background-color: #3367d6;
            }
            QPushButton#closeBtn {
                background-color: transparent;
                color: #666;
                font-size: 16px;
                padding: 0;
            }
            QPushButton#closeBtn:hover {
                color: #ff4d4f;
            }
            QLabel {
                font-size: 15px;
                font-weight: 600;
                color: #333;
                font-family: "Microsoft YaHei", "PingFang SC";
            }
        """)

        # 主布局
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # 标题栏（包含标题和关闭按钮）
        title_layout = QHBoxLayout()
        title_label = QLabel("✨ 桌面精灵")
        # 关闭按钮
        close_btn = QPushButton("×")
        close_btn.setObjectName("closeBtn")
        close_btn.setFixedSize(28, 28)
        close_btn.clicked.connect(self.close)
        # 标题栏布局
        title_layout.addWidget(title_label)
        title_layout.addStretch()
        title_layout.addWidget(close_btn)
        main_layout.addLayout(title_layout)

        # 聊天显示区域
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)  # 只读，禁止编辑
        self.chat_display.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )
        main_layout.addWidget(self.chat_display)

        # 输入区域
        input_layout = QHBoxLayout()
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("输入你的问题，按回车或点击发送 ↵")
        self.input_edit.returnPressed.connect(self.send_message)  # 回车发送
        send_btn = QPushButton("发送")
        send_btn.clicked.connect(self.send_message)
        # 输入区域布局
        input_layout.addWidget(self.input_edit)
        input_layout.addWidget(send_btn)
        main_layout.addLayout(input_layout)

        # 设置主布局
        self.setLayout(main_layout)

    def send_message(self):
        """发送用户输入的消息"""
        # 获取并清理输入内容
        prompt = self.input_edit.text().strip()
        if not prompt:
            return  # 空输入不处理

        # 清空输入框，显示用户消息
        self.input_edit.clear()
        self.chat_display.append(f"🧑 你：{prompt}")
        thinking_text = "🤖 精灵：正在思考...\n"
        self.chat_display.append(thinking_text)
        
        # 记录"正在思考"的起始位置，用于后续替换
        self.last_cursor_pos = self.chat_display.textCursor().position() - len(thinking_text)
        
        # 启动Ollama调用线程
        self.worker = OllamaWorker(prompt)
        self.worker.reply_signal.connect(self.update_reply)
        self.worker.error_signal.connect(self.show_error)
        self.worker.start()

    def update_reply(self, reply):
        """实时更新模型回复内容"""
        # 定位到"正在思考"的位置，替换为实际回复
        cursor = self.chat_display.textCursor()
        cursor.setPosition(self.last_cursor_pos)
        cursor.movePosition(cursor.MoveOperation.End, cursor.MoveMode.KeepAnchor)
        self.chat_display.setTextCursor(cursor)
        self.chat_display.insertPlainText(f"🤖 精灵：{reply}\n")

    def show_error(self, error_msg):
        """显示错误信息"""
        self.chat_display.append(error_msg)

    # ========== 窗口拖动功能 ==========
    def mousePressEvent(self, event):
        """鼠标按下时记录初始位置"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
            event.accept()

    def mouseMoveEvent(self, event):
        """鼠标拖动时移动窗口"""
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()

    def mouseReleaseEvent(self, event):
        """鼠标释放时恢复光标样式"""
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        event.accept()

if __name__ == "__main__":
    # 启动应用
    app = QApplication(sys.argv)
    # 设置全局字体，避免中文乱码
    app.setFont(QFont("Microsoft YaHei", 9))
    # 创建并显示窗口
    sprite = DesktopSprite()
    sprite.show()
    # 运行应用主循环
    sys.exit(app.exec())