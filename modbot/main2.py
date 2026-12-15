import asyncio
import sys

from pymodbus.server import ModbusTcpServer
from PySide6.QtWidgets import (QApplication, QCheckBox, QLabel, QLineEdit,
                               QMainWindow)
from qasync import QEventLoop, asyncSlot

from modbot.ui_main import Ui_MainWindow

MAX_DEVICE = 16


class Application:
    def __init__(self, base_addr: str):
        self.base_addr: str = base_addr
        self.servers: list[ModbusTcpServer | None] = [None] * (MAX_DEVICE + 1)

    async def start(self, id: int):
        print(f"Starting Modbus server {id}...")

        # server = create_modbus_dev(f"{self.base_addr}.{id}", 5020, gd81_register_map)

        # self.servers[id] = server

        # await server.serve_forever(background=True)

    async def stop(self, id: int):
        print(f"Stopping Modbus server {id}...")

        if self.servers[id] is not None:
            await self.servers[id].shutdown()

            self.servers[id] = None


class MainWindow(QMainWindow):
    STATUS_STOPPED: int = 0
    STATUS_RUNNING: int = 1
    STATUS_ERROR: int = 2

    STATUS_STYLES: list[str] = [
        "color: black;",
        "color: green;",
        "color: red;",
    ]

    dev_status: list[int] = [STATUS_STOPPED] * (MAX_DEVICE + 1)
    dev_status_reg: list[int] = [0] * (MAX_DEVICE + 1)

    def __init__(self, app_logic: Application):
        super().__init__()

        self.app_logic = app_logic

        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        for x in range(1, MAX_DEVICE + 1):
            enable = self.child(x, QCheckBox, "sta_enable")

            if enable is None:
                break

            enable.checkStateChanged.connect(
                lambda state, x=x: self.on_enable(x, state.value == 2)
            )

            for n in range(0, 16):
                print(f"init sta_bit{n}")
                bit = self.child(x, QCheckBox, f"sta_bit{n}")
                bit.checkStateChanged.connect(
                    lambda state, x=x, n=n: self.on_bit(x, n, state.value == 2)
                )

            conc = self.child(x, QLineEdit, "sta_conc")
            conc.editingFinished.connect(
                lambda x=x, conc=conc: self.on_conc_changed(x, conc.text())
            )

    def child(self, dev_id: int, widget_type, prefix: str):
        print(f"find child: {prefix}_{dev_id}")
        return self.findChild(widget_type, f"{prefix}_{dev_id}")

    def update_style(self, dev_id: int):
        self.child(dev_id, QLabel, "sta_title").setStyleSheet(
            self.STATUS_STYLES[self.dev_status[dev_id]]
        )

    def on_enable(self, dev_id: int, checked: bool):
        print(f"Enabled: {dev_id}, {checked}")

        if checked:
            self.dev_status[dev_id] = self.STATUS_RUNNING
        else:
            self.dev_status[dev_id] = self.STATUS_STOPPED

        self.update_style(dev_id)

    def on_bit(self, dev_id: int, bit_n: int, checked: bool):
        if checked:
            self.dev_status_reg[dev_id] |= 1 << bit_n
        else:
            self.dev_status_reg[dev_id] &= ~(1 << bit_n)

        print(f"new status reg = {self.dev_status_reg[dev_id]:016b}")

        if self.dev_status[dev_id] == self.STATUS_RUNNING:
            self.dev_status[dev_id] = self.STATUS_ERROR

        self.update_style(dev_id)

    def on_conc_changed(self, dev_id: int, text: str):
        if self.dev_status[dev_id] == self.STATUS_STOPPED:
            return

        print(f"Text changed: {dev_id} {text}")


async def main(_app):
    window = MainWindow(Application("10.1.2"))
    window.show()

    await asyncio.Event().wait()


if __name__ == "__main__":
    app = QApplication(sys.argv)

    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)

    with loop:
        loop.run_until_complete(main(app))

    # window = MainWindow()
    # window.show()

    # sys.exit(app.exec())
