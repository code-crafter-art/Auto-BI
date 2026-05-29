"use client";

import React, { useMemo } from "react";
import ReactECharts from "echarts-for-react";

import type { ChartConfig, ChartDataPoint, ChartSeries } from "@/lib/api/types";

interface EChartsRendererProps {
  option: ChartConfig;
  style?: React.CSSProperties;
  className?: string;
}

function isChartDataPoint(value: number | string | ChartDataPoint): value is ChartDataPoint {
  return typeof value === "object" && value !== null && "value" in value;
}

/** 不需要 xAxis/yAxis 的图表类型 */
const AXISLESS_TYPES = new Set(["pie", "radar", "funnel", "treemap", "gauge"]);

function normalizeOption(rawOption: ChartConfig) {
  const chartType = rawOption.type || rawOption.series?.[0]?.type || "bar";
  const series = Array.isArray(rawOption.series) ? rawOption.series : [];

  const base = {
    backgroundColor: "transparent",
    grid: { top: 32, right: 24, bottom: 40, left: 56 },
  };

  // 饼图 / 环形图
  if (chartType === "pie") {
    const xData = rawOption.xAxis?.data || [];
    const seriesData = series[0]?.data || [];
    const pieData = seriesData.map((item, idx) => {
      if (isChartDataPoint(item)) {
        return { name: item.name ?? xData[idx] ?? `分类${idx + 1}`, value: item.value };
      }
      return { name: xData[idx] ?? `分类${idx + 1}`, value: item };
    });

    return {
      backgroundColor: "transparent",
      grid: { top: 8, right: 8, bottom: 8, left: 8 },
      tooltip: rawOption.tooltip || { trigger: "item" },
      legend: rawOption.legend || { bottom: 0, textStyle: { fontSize: 11, color: "#64748b" } },
      series: [
        {
          name: series[0]?.name || "数据",
          type: "pie",
          radius: ["35%", "65%"],
          label: { show: false },
          emphasis: {
            label: { show: true, fontSize: 13, fontWeight: "bold" },
            itemStyle: { shadowBlur: 10, shadowColor: "rgba(0,0,0,0.15)" },
          },
          data: pieData,
        },
      ],
    };
  }

  // 雷达图
  if (chartType === "radar") {
    const indicator = (rawOption.xAxis?.data || []).map((name) => ({ name }));
    return {
      backgroundColor: "transparent",
      tooltip: rawOption.tooltip || {},
      legend: rawOption.legend || { textStyle: { fontSize: 11, color: "#64748b" } },
      radar: { indicator, radius: "65%" },
      series: series.map((s) => ({
        ...s,
        type: "radar",
        data: s.data ? [{ value: s.data }] : [],
      })),
    };
  }

  // 漏斗图
  if (chartType === "funnel") {
    const xData = rawOption.xAxis?.data || [];
    const sData = series[0]?.data || [];
    const funnelData = sData.map((item, idx) => {
      if (isChartDataPoint(item)) return { name: item.name || `step${idx + 1}`, value: item.value };
      return { name: xData[idx] || `step${idx + 1}`, value: item };
    });
    return {
      backgroundColor: "transparent",
      tooltip: rawOption.tooltip || { trigger: "item" },
      legend: rawOption.legend || { bottom: 0, textStyle: { fontSize: 11, color: "#64748b" } },
      series: [{ type: "funnel", data: funnelData, ...series[0] }],
    };
  }

  // 矩形树图
  if (chartType === "treemap") {
    const xData = rawOption.xAxis?.data || [];
    const sData = series[0]?.data || [];
    const treeData = sData.map((item, idx) => {
      if (isChartDataPoint(item)) return { name: item.name || `item${idx + 1}`, value: item.value };
      return { name: xData[idx] || `item${idx + 1}`, value: item };
    });
    return {
      backgroundColor: "transparent",
      tooltip: rawOption.tooltip || { trigger: "item" },
      series: [{ type: "treemap", data: treeData, ...series[0] }],
    };
  }

  // 热力图
  if (chartType === "heatmap") {
    return {
      backgroundColor: "transparent",
      grid: { top: 32, right: 24, bottom: 40, left: 56 },
      tooltip: rawOption.tooltip || { position: "top" },
      xAxis: {
        type: "category",
        data: rawOption.xAxis?.data || [],
        splitArea: { show: true },
      },
      yAxis: {
        type: "category",
        data: rawOption.yAxis?.data || [],
        splitArea: { show: true },
      },
      visualMap: { min: 0, max: null as unknown as number, calculable: true, orient: "horizontal", left: "center", bottom: 0 },
      series: series.map((s) => ({ ...s, type: "heatmap", label: { show: true } })),
    };
  }

  // 默认: bar / line / area / scatter / 双轴
  const hasDualAxis = series.some((s) => s.yAxisIndex !== undefined);

  return {
    ...base,
    tooltip: rawOption.tooltip || {
      trigger: "axis",
      backgroundColor: "rgba(255,255,255,0.95)",
      borderColor: "#e2e8f0",
      borderWidth: 1,
      textStyle: { fontSize: 12, color: "#334155" },
    },
    legend: {
      ...(rawOption.legend || {}),
      textStyle: { fontSize: 11, color: "#64748b" },
    },
    xAxis: hasDualAxis
      ? [{ type: "category", data: rawOption.xAxis?.data || [], axisLine: { lineStyle: { color: "#e2e8f0" } }, axisLabel: { color: "#64748b", fontSize: 11 } }]
      : { type: "category", data: rawOption.xAxis?.data || [], axisLine: { lineStyle: { color: "#e2e8f0" } }, axisLabel: { color: "#64748b", fontSize: 11 }, axisTick: { alignWithLabel: true } },
    yAxis: hasDualAxis
      ? [
          { type: "value", name: "", splitLine: { lineStyle: { color: "#f1f5f9", type: "dashed" as const } }, axisLabel: { color: "#64748b", fontSize: 11 } },
          { type: "value", name: "", splitLine: { show: false }, axisLabel: { color: "#64748b", fontSize: 11 }, gridIndex: 0 },
        ]
      : { type: "value", name: "", nameTextStyle: { color: "#94a3b8", fontSize: 11 }, splitLine: { lineStyle: { color: "#f1f5f9", type: "dashed" as const } }, axisLabel: { color: "#64748b", fontSize: 11 } },
    series: series.map((item: ChartSeries) => ({
      ...item,
      type: item.type || (chartType === "area" ? "line" : chartType),
      ...(chartType === "area" ? { areaStyle: item.areaStyle || {} } : {}),
      ...(item.type === "line" && chartType !== "line" ? { yAxisIndex: 1 } : {}),
      ...(!AXISLESS_TYPES.has(chartType) && !hasDualAxis ? { barMaxWidth: 48, itemStyle: { borderRadius: [4, 4, 0, 0], ...(item.itemStyle as object) } } : {}),
    })),
  };
}

export default function EChartsRenderer({ option, style, className }: EChartsRendererProps) {
  const normalizedOption = useMemo(() => normalizeOption(option), [option]);

  return (
    <ReactECharts
      option={normalizedOption}
      notMerge={true}
      lazyUpdate={true}
      style={{ width: "100%", height: "360px", ...style }}
      className={className}
    />
  );
}
