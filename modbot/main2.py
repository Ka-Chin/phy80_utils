import asyncio
import sys
import typing as t
from functools import partial
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError
from pymodbus.pdu.exceptionresponse import ExceptionResponse
from pymodbus.server import ModbusTcpServer
from pymodbus.simulator import SimAction
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QLabel,
                               QLineEdit, QMainWindow)
from qasync import QEventLoop, asyncSlot

from modbot.moddev import create_modbus_dev
from modbot.ui_main import Ui_MainWindow

MAX_DEVICE = 16


class DevConfig(BaseModel):
    registers: list[dict[str, int | float | str | list[int]]]


class Config(BaseModel):
    ip_base: str
    port: int

    devs: list[DevConfig]


def load_my_config(path: Path) -> Config:
    with path.open("r") as f:
        try:
            return Config.model_validate(yaml.safe_load(f))
        except ValidationError as e:
            raise e


class Application:
    def __init__(self, config: Config):
        self.config: Config = config
        self.servers: list[ModbusTcpServer | None] = [None] * (MAX_DEVICE + 1)

    async def start(self, id: int, action: SimAction):
        print(f"Starting Modbus server {id}...")

        server = create_modbus_dev(
            f"{self.config.ip_base}.{id}",
            self.config.port,
            self.config.devs[id - 1].registers,
            action,
        )
        self.servers[id] = server
        await server.serve_forever(background=True)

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
    dev_conc_value: list[int] = [0] * (MAX_DEVICE + 1)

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
                bit = self.child(x, QCheckBox, f"sta_bit{n}")
                bit.checkStateChanged.connect(
                    lambda state, x=x, n=n: self.on_bit(x, n, state.value == 2)
                )

            conc = self.child(x, QLineEdit, "sta_conc")
            conc.editingFinished.connect(
                lambda x=x, conc=conc: self.on_conc_changed(x, conc.text())
            )

    @asyncSlot()
    async def start_server(self, dev_id: int, action: SimAction):
        await self.app_logic.start(dev_id, action)

    @asyncSlot()
    async def stop_server(self, dev_id: int):
        await self.app_logic.stop(dev_id)

    def child(self, dev_id: int, widget_type: type, prefix: str) -> QFrame:
        return t.cast(QFrame, self.findChild(widget_type, f"{prefix}_{dev_id}"))

    def update_style(self, dev_id: int):
        if self.dev_status[dev_id] != self.STATUS_STOPPED:
            if (self.dev_status_reg[dev_id] & ~0xF) == 0:
                self.dev_status[dev_id] = self.STATUS_RUNNING
            else:
                self.dev_status[dev_id] = self.STATUS_ERROR

        self.child(dev_id, QLabel, "sta_title").setStyleSheet(
            self.STATUS_STYLES[self.dev_status[dev_id]]
        )

    async def device_action(
        self,
        dev_id: int,
        function_code: int,
        start_address: int,
        address: int,
        count: int,
        current_registers: list[int],
        set_values: list[int] | list[bool] | None,
    ) -> ExceptionResponse | None:
        if function_code in (3, 4):  # read
            end_address = address + count
            if 22 >= start_address and 23 <= end_address:
                current_registers[22 - start_address] = self.dev_status_reg[dev_id]
                current_registers[23 - start_address] = self.dev_conc_value[dev_id]

        return None

    @asyncSlot()
    async def on_enable(self, dev_id: int, checked: bool):
        print(f"Enabled: {dev_id}, {checked}")

        if checked:
            self.dev_status[dev_id] = self.STATUS_RUNNING
            await self.start_server(dev_id, partial(self.device_action, dev_id))
        else:
            self.dev_status[dev_id] = self.STATUS_STOPPED
            await self.stop_server(dev_id)

        self.update_style(dev_id)

    def on_bit(self, dev_id: int, bit_n: int, checked: bool):
        if checked:
            self.dev_status_reg[dev_id] |= 1 << bit_n
        else:
            self.dev_status_reg[dev_id] &= ~(1 << bit_n)

        print(f"new status reg = {self.dev_status_reg[dev_id]:016b}")

        self.update_style(dev_id)

    def on_conc_changed(self, dev_id: int, text: str):
        if self.dev_status[dev_id] == self.STATUS_STOPPED:
            return

        print(f"Text changed: {dev_id} {text}")
        self.dev_conc_value[dev_id] = int(text)


async def main(cfg: Config):
    window = MainWindow(Application(cfg))
    window.show()

    _ = await asyncio.Event().wait()


if __name__ == "__main__":
    config_file = Path("config.yaml")

    if not config_file.exists():
        _ = (Path("modbot") / "config.orig").copy(config_file)

    config = load_my_config(config_file)

    app = QApplication(sys.argv)

    loop = QEventLoop(app)  # pyright: ignore[reportAny]
    asyncio.set_event_loop(loop)  # pyright: ignore[reportAny]

    with loop:
        loop.run_until_complete(main(config))  # pyright: ignore[reportAny]
