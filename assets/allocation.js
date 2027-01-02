(function () {
  function draw() {
    if (!window.echarts) return;
    drawPositioning();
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

  function drawPositioning() {
    var host = document.getElementById("chart-positioning");
    var raw = document.getElementById("positioning-chart-data");
    if (!host || !raw) return;
    var rows = JSON.parse(raw.textContent);
    var chart = echarts.init(host);
    var view = "duration";

    function label(row) {
      var missing = view === "duration" && (row.bench_dur == null || row.book_dur == null);
      return row.name + "\n" + row.id + (missing ? " · U" : "");
    }
    function value(row, side) {
      if (view === "duration") return side === "bench" ? row.bench_dur : row.book_dur;
      return side === "bench" ? row.bench_w : row.book_w;
    }
    function activeText(row) {
      var bench = value(row, "bench");
      var book = value(row, "book");
      if (bench == null || book == null) return "U";
      var diff = book - bench;
      var unit = view === "duration" ? "y" : "%";
      var digits = view === "duration" ? 3 : 2;
      return (diff >= 0 ? "+" : "") + diff.toFixed(digits) + unit;
    }
    function render() {
      var mobile = window.innerWidth < 760;
      chart.setOption({
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
        legend: { data: ["Benchmark", "Book"], top: 0 },
        grid: { left: mobile ? 8 : 12, right: mobile ? 52 : 72, top: 36, bottom: 28, containLabel: true },
        xAxis: { type: "value", name: view === "duration" ? "Years" : "% NAV", nameGap: 8 },
        yAxis: {
          type: "category",
          inverse: true,
          data: rows.map(label),
          axisLabel: {
            fontSize: mobile ? 10 : 12,
            lineHeight: mobile ? 13 : 15,
            formatter: function (text) {
              var parts = String(text).split("\n");
              return "{name|" + parts[0] + "}\n{ticker|" + (parts[1] || "") + "}";
            },
            rich: {
              name: { color: "#1f2937", fontSize: mobile ? 10 : 12, width: mobile ? 148 : 280, overflow: "break" },
              ticker: { color: "#6b7280", fontSize: mobile ? 9 : 11 }
            }
          }
        },
        series: [
          {
            name: "Benchmark",
            type: "bar",
            data: rows.map(function (row) { return value(row, "bench"); }),
            itemStyle: { color: "#9ca3af" },
            barGap: "20%"
          },
          {
            name: "Book",
            type: "bar",
            data: rows.map(function (row) { return value(row, "book"); }),
            itemStyle: { color: "#0f6e6a" },
            label: {
              show: true,
              position: "right",
              color: "#1b2a4a",
              fontSize: mobile ? 10 : 11,
              formatter: function (item) {
                var row = rows[item.dataIndex];
                if (value(row, "bench") == null || value(row, "book") == null) return "U";
                return activeText(row);
              }
            }
          }
        ]
      }, true);
      chart.resize();
    }
    document.querySelectorAll(".chart-toggle-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        view = btn.getAttribute("data-view");
        document.querySelectorAll(".chart-toggle-btn").forEach(function (other) {
          other.classList.toggle("cur", other === btn);
        });
        render();
      });
    });
    window.addEventListener("resize", function () { chart.resize(); render(); });
    render();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", draw);
  else draw();
})();
