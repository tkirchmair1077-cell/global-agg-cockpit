(function () {
  function draw() {
    if (!window.echarts) return;
    fetch("data/allocation/charts.json").then(function (r) { return r.json(); }).then(function (charts) {
      var back = document.getElementById("chart-backtest");
      if (back && charts.illustrative) {
        var c = echarts.init(back);
        c.setOption({
          title: { text: charts.illustrative.label, left: "center", textStyle: { fontSize: 14 } },
          tooltip: { trigger: "axis" },
          legend: { data: ["Model", "Benchmark"], bottom: 0 },
          xAxis: { type: "category", data: charts.illustrative.dates },
          yAxis: { type: "value", scale: true },
          series: [
            { name: "Model", type: "line", showSymbol: false, data: charts.illustrative.model_nav },
            { name: "Benchmark", type: "line", showSymbol: false, data: charts.illustrative.benchmark_nav }
          ]
        });
      }
      var w = document.getElementById("chart-weights");
      if (w && charts.active_weights) {
        var cw = echarts.init(w);
        cw.setOption({
          tooltip: { trigger: "axis" },
          xAxis: { type: "value" },
          yAxis: { type: "category", data: charts.active_weights.map(function (d) { return d.name || d.id; }) },
          series: [{ type: "bar", data: charts.active_weights.map(function (d) { return d.pct; }) }]
        });
      }
      var s = document.getElementById("chart-sleeve");
      if (s && charts.sleeves) {
        var cs = echarts.init(s);
        cs.setOption({
          tooltip: { trigger: "axis" },
          xAxis: { type: "category", data: charts.sleeves.map(function (d) { return d.sleeve; }) },
          yAxis: { type: "value" },
          series: [{ type: "bar", data: charts.sleeves.map(function (d) { return d.rc_pct; }) }]
        });
      }
    }).catch(function () {});
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", draw);
  else draw();
})();
