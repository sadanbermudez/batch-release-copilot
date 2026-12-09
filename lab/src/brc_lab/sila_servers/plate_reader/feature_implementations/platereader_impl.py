"""SiLA 2 PlateReader feature backed by the pure simulation in brc_lab.sim.physics."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

from sila2.server import MetadataDict

from ....sim.physics import InstrumentError, PlateReaderSim, plate_from_json
from ..generated.platereader import (
    DeviceBusy,
    InvalidParameter,
    LidOpen,
    LoadPlate_Responses,
    NoPlate,
    PlateReaderBase,
    ReadAbsorbance_Responses,
    Recover_Responses,
    SetTemperature_Responses,
    TemperatureNotReached,
)

if TYPE_CHECKING:
    from ..server import Server

_ERRORS = {"LidOpen": LidOpen, "TemperatureNotReached": TemperatureNotReached, "DeviceBusy": DeviceBusy,
           "NoPlate": NoPlate, "InvalidParameter": InvalidParameter}


def _raise(e: InstrumentError):
    raise _ERRORS.get(e.code, InvalidParameter)(str(e)) from e


class PlateReaderImpl(PlateReaderBase):
    def __init__(self, parent_server: Server, sim: PlateReaderSim) -> None:
        super().__init__(parent_server=parent_server)
        self.sim = sim

    def get_DeviceState(self, *, metadata: MetadataDict) -> str:
        return self.sim.state

    def get_CurrentTemperature(self, *, metadata: MetadataDict) -> float:
        return round(self.sim.current_temperature(), 2)

    def get_IsLidOpen(self, *, metadata: MetadataDict) -> bool:
        return self.sim.lid_open

    def LoadPlate(self, PlateJson: str, *, metadata: MetadataDict) -> LoadPlate_Responses:
        try:
            self.sim.load_plate(plate_from_json(PlateJson))
        except InstrumentError as e:
            _raise(e)
        return LoadPlate_Responses()

    def SetTemperature(self, TargetCelsius: float, *, metadata: MetadataDict) -> SetTemperature_Responses:
        try:
            self.sim.set_temperature(TargetCelsius)
        except InstrumentError as e:
            _raise(e)
        return SetTemperature_Responses()

    def ReadAbsorbance(self, WavelengthNm: int, *, metadata: MetadataDict) -> ReadAbsorbance_Responses:
        try:
            return ReadAbsorbance_Responses(json.dumps(self.sim.read_absorbance(WavelengthNm)))
        except InstrumentError as e:
            _raise(e)

    def Recover(self, *, metadata: MetadataDict) -> Recover_Responses:
        self.sim.recover()
        return Recover_Responses()
