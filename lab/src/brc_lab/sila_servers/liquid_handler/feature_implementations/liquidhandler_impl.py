"""SiLA 2 LiquidHandler feature backed by brc_lab.sim.physics.LiquidHandlerSim."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

from sila2.server import MetadataDict

from ....sim.physics import InstrumentError, LiquidHandlerSim, plate_to_json
from ..generated.liquidhandler import (
    DeviceInError,
    ExportPlate_Responses,
    InvalidParameter,
    LiquidHandlerBase,
    NewPlate_Responses,
    Recover_Responses,
    RunTransfers_Responses,
    SourceEmpty,
    TipMissing,
    UnknownSource,
    VolumeOutOfRange,
    WellOverflow,
)

if TYPE_CHECKING:
    from ..server import Server

_ERRORS = {c.__name__: c for c in (DeviceInError, InvalidParameter, SourceEmpty, TipMissing,
                                   UnknownSource, VolumeOutOfRange, WellOverflow)}


class LiquidHandlerImpl(LiquidHandlerBase):
    def __init__(self, parent_server: Server, sim: LiquidHandlerSim) -> None:
        super().__init__(parent_server=parent_server)
        self.sim = sim

    def get_DeviceState(self, *, metadata: MetadataDict) -> str:
        return self.sim.state

    def get_Sources(self, *, metadata: MetadataDict) -> str:
        # concentrations of samples are deliberately not exposed (the assay measures them)
        return json.dumps({k: {"volume_ul": round(v["volume_ul"], 1), "reagent": v["reagent"]}
                           for k, v in self.sim.sources.items()})

    def NewPlate(self, *, metadata: MetadataDict) -> NewPlate_Responses:
        self.sim.new_plate()
        return NewPlate_Responses()

    def RunTransfers(self, TransfersJson: str, *, metadata: MetadataDict) -> RunTransfers_Responses:
        try:
            transfers = json.loads(TransfersJson)
            done = 0
            for t in transfers:
                self.sim.transfer(str(t["source"]), str(t["well"]), float(t["volume_ul"]))
                done += 1
        except InstrumentError as e:
            raise _ERRORS.get(e.code, InvalidParameter)(f"{e} (after {done} transfers)") from e
        except (KeyError, TypeError, ValueError) as e:
            raise InvalidParameter(f"malformed transfer list: {e}") from e
        return RunTransfers_Responses(done)

    def ExportPlate(self, *, metadata: MetadataDict) -> ExportPlate_Responses:
        return ExportPlate_Responses(plate_to_json(self.sim.plate))

    def Recover(self, *, metadata: MetadataDict) -> Recover_Responses:
        self.sim.recover()
        return Recover_Responses()
