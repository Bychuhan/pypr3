from typing import Any


from pypr3.player.chart import Chart
from pypr3.player.chart.phi.objs import PhiChart
from pypr3.player.chart.rpe.objs import RpeChart
from pypr3.player.chart.extra.objs import ExtraChart


class ChartParser:
    @staticmethod
    def from_dict(
        data: dict[Any, Any], chart_class: type[Chart] | None = None
    ) -> Chart:
        if not chart_class is None:
            return chart_class.from_any(data)
        else:
            chart_type: type[Chart]
            if "META" in data:
                chart_type = RpeChart
            elif "formatVersion" in data:
                chart_type = PhiChart
            elif "effects" in data or "videos" in data:
                chart_type = ExtraChart
            else:
                raise ValueError(f"Unknown chart format: {list(data.keys())}")

            return chart_type.from_any(data)
