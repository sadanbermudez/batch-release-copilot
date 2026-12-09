"""Bench: owns (or connects to) the two SiLA servers and exposes thin client calls.

`Bench.start_local()` runs both simulators in-process on loopback (insecure gRPC, no
discovery) -- used by tests, the demo and the eval. In a real deployment the clients
would connect to TLS-enabled servers found via SiLA discovery.
"""
from __future__ import annotations

import json
import socket
import time
from dataclasses import dataclass, field

from sila2.client import SilaClient

from .sila_servers.liquid_handler.server import Server as HandlerServer
from .sila_servers.plate_reader.server import Server as ReaderServer
from .sim.physics import LiquidHandlerSim, PlateReaderSim


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class Bench:
    reader_client: SilaClient
    handler_client: SilaClient
    reader_sim: PlateReaderSim | None = None
    handler_sim: LiquidHandlerSim | None = None
    _servers: list = field(default_factory=list)

    @classmethod
    def start_local(cls, samples: dict[str, float] | None = None, seed: int = 0,
                    ramp_c_per_s: float = 50.0) -> "Bench":
        """samples: sample id -> true protein concentration (ug/mL), hidden from the agent."""
        rsim = PlateReaderSim(seed=seed, ramp_c_per_s=ramp_c_per_s)
        hsim = LiquidHandlerSim()
        for sid, conc in (samples or {}).items():
            hsim.sources[sid] = {"protein_ug_ml": conc, "reagent": False, "volume_ul": 1000.0}
        rs, hs = ReaderServer(sim=rsim), HandlerServer(sim=hsim)
        rp, hp = _free_port(), _free_port()
        rs.start_insecure("127.0.0.1", rp, enable_discovery=False)
        hs.start_insecure("127.0.0.1", hp, enable_discovery=False)
        rc = SilaClient("127.0.0.1", rp, insecure=True)
        hc = SilaClient("127.0.0.1", hp, insecure=True)
        return cls(rc, hc, rsim, hsim, [rs, hs])

    def stop(self):
        for s in self._servers:
            s.stop()

    # --- reads -------------------------------------------------------
    def status(self) -> dict:
        r, h = self.reader_client.PlateReader, self.handler_client.LiquidHandler
        return {
            "reader": {"state": r.DeviceState.get(), "lid_open": r.IsLidOpen.get(),
                       "temperature_c": r.CurrentTemperature.get()},
            "handler": {"state": h.DeviceState.get(), "sources": json.loads(h.Sources.get())},
        }

    # --- actions (only reachable through the approval-gated runner) --------
    def execute_transfers(self, transfers: list[dict]) -> int:
        h = self.handler_client.LiquidHandler
        h.NewPlate()
        return h.RunTransfers(json.dumps(transfers)).Executed

    def read_plate(self, wavelength_nm: int, incubate_c: float | None, wait_s: float = 10.0) -> dict[str, float]:
        h, r = self.handler_client.LiquidHandler, self.reader_client.PlateReader
        r.LoadPlate(h.ExportPlate().PlateJson)
        if incubate_c is not None:
            r.SetTemperature(incubate_c)
            deadline = time.monotonic() + wait_s
            while abs(r.CurrentTemperature.get() - incubate_c) > 0.5 and time.monotonic() < deadline:
                time.sleep(0.05)
        return json.loads(r.ReadAbsorbance(wavelength_nm).ReadingsJson)

    def recover(self):
        self.handler_client.LiquidHandler.Recover()
        self.reader_client.PlateReader.Recover()
