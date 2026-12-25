"use client";

import React, { useMemo } from "react";
import ReactECharts from "echarts-for-react";

import type { ChartConfig, ChartDataPoint, ChartSeries } from "@/lib/api/types";

interface EChartsRendererProps {
  option: ChartConfig;
  style?: React.CSSProperties;
  className?: string;
}

const SAPPHIRE_PALETTE = ["#2563eb", "#0ea5e9", "#059669", "#f59e0b", "#6366f1", "#0f172a"];

function isChartDataPoint(value: number | string | ChartDataPoint): value is ChartDataPoint {
  return typeof value === "object" && value !== null && "value" in value;
}

function makeBarGradient(hex: string) {
  return {
    type: "linear" as const,
    x: 0,
    y: 0,
    x2: 0,
    y2: 1,
    colorStops: [
      { offset: 0, color: hex },
      { offset: 1, color: `${hex}aa` },
    ],
  };
}

function makeAreaGradient(hex: string) {
  return {
    type: "linear" as const,
    x: 0,
    y: 0,
    x2: 0,
    y2: 1,
    colorStops: [
      { offset: 0, color: `${hex}2e` },
      { offset: 1, color: `${hex}02` },
    ],
  };
}

function normalizeOption(rawOption: ChartConfig) {
  const chartType = rawOption.type || rawOption.series?.[0]?.type || "bar";
  const series = Array.isArray(rawOption.series) ? rawOption.series : [];

  const commonTooltip = {
    backgroundColor: "rgba(11, 16, 27, 0.94)",
    borderColor: "rgba(255, 255, 255, 0.12)",
    borderWidth: 1,
    padding: [9, 13],
    textStyle: { fontSize: 12, color: "#f8fafc", fontFamily: "var(--font-geist-sans), sans-serif" },
    extraCssText: "border-radius: 10px; box-shadow: 0 12px 32px rgba(15,23,42,0.22); backdrop-filter: blur(8px);",
  };

  if (chartType === "pie") {
    const xData = rawOption.xAxis?.data || [];
    const seriesData = series[0]?.data || [];
    const pieData = seriesData.map((item, idx) =>
      isChartDataPoint(item)
        ? { name: item.name ?? xData[idx] ?? `分类${idx + 1}`, value: item.value }
        : { name: xData[idx] ?? `分类${idx + 1}`, value: item }
    );
    return {
      color: SAPPHIRE_PALETTE,
      backgroundColor: "transparent",
      tooltip: { ...commonTooltip, trigger: "item", ...(rawOption.tooltip || {}) },
      legend: {
        bottom: 0,
        icon: "circle",
        itemWidth: 8,
        itemHeight: 8,
        textStyle: { fontSize: 11, color: "#52525b" },
        ...(rawOption.legend || {}),
      },
      series: [
        {
          name: series[0]?.name || "占比",
          type: "pie",
          radius: ["50%", "76%"],
          center: ["50%", "44%"],
          padAngle: 3,
          itemStyle: { borderRadius: 6, borderColor: "#ffffff", borderWidth: 1.5 },
          label: { show: false },
          emphasis: {
            scale: true,
            scaleSize: 5,
            label: { show: true, fontSize: 12, fontWeight: 600, color: "#09090b" },
          },
          data: pieData,
        },
      ],
    };
  }

  if (chartType === "radar") {
    const indicator = (rawOption.xAxis?.data || []).map((name) => ({ name }));
    return {
      color: SAPPHIRE_PALETTE,
      backgroundColor: "transparent",
      tooltip: { ...commonTooltip, ...(rawOption.tooltip || {}) },
      legend: { bottom: 0, textStyle: { fontSize: 11, color: "#52525b" }, ...(rawOption.legend || {}) },
      radar: {
        indicator,
        radius: "62%",
        splitLine: { lineStyle: { color: "#e4e4e7" } },
        splitArea: { areaStyle: { color: ["#ffffff", "#f8fafc"] } },
        axisLine: { lineStyle: { color: "#e4e4e7" } },
      },
      series: series.map((s) => ({
        ...s,
        type: "radar",
        areaStyle: { opacity: 0.14 },
        data: s.data ? [{ value: s.data }] : [],
      })),
    };
  }

  const hasDualAxis = series.some((s) => s.yAxisIndex !== undefined);

  return {
    color: SAPPHIRE_PALETTE,
    backgroundColor: "transparent",
    grid: { top: 30, right: hasDualAxis ? 48 : 20, bottom: 36, left: 52 },
    tooltip: {
      ...commonTooltip,
      trigger: "axis",
      axisPointer: {
        type: chartType === "bar" ? "shadow" : "line",
        shadowStyle: { color: "rgba(37, 99, 235, 0.05)" },
        lineStyle: { color: "rgba(37, 99, 235, 0.35)", type: "dashed" },
      },
      ...(rawOption.tooltip || {}),
    },
    legend: {
      top: 0,
      right: 0,
      icon: "circle",
      itemWidth: 7,
      itemHeight: 7,
      textStyle: { fontSize: 11, color: "#64748b" },
      ...(rawOption.legend || {}),
    },
    xAxis: hasDualAxis
      ? [{
          type: "category",
          data: rawOption.xAxis?.data || [],
          axisLine: { lineStyle: { color: "#e2e8f0" } },
          axisTick: { show: false },
          axisLabel: { color: "#64748b", fontSize: 11, margin: 10 },
        }]
      : {
          type: "category",
          data: rawOption.xAxis?.data || [],
          axisLine: { lineStyle: { color: "#e2e8f0" } },
          axisTick: { show: false },
          axisLabel: { color: "#64748b", fontSize: 11, margin: 10 },
        },
    yAxis: hasDualAxis
      ? [
          { type: "value", splitLine: { lineStyle: { color: "#f1f5f9", type: "dashed" } }, axisLabel: { color: "#64748b", fontSize: 11 } },
          { type: "value", splitLine: { show: false }, axisLabel: { color: "#64748b", fontSize: 11 } },
        ]
      : {
          type: "value",
          splitLine: { lineStyle: { color: "#f1f5f9", type: "dashed" } },
          axisLabel: { color: "#64748b", fontSize: 11 },
        },
    series: series.map((item: ChartSeries, idx: number) => {
      const resolvedType = item.type || (chartType === "area" ? "line" : chartType);
      const hex = SAPPHIRE_PALETTE[idx % SAPPHIRE_PALETTE.length];
      return {
        ...item,
        type: resolvedType,
        ...(resolvedType === "line"
          ? {
              smooth: 0.35,
              showSymbol: false,
              symbolSize: 7,
              lineStyle: { width: 2.25, color: hex },
              areaStyle: item.areaStyle || (chartType === "area" ? makeAreaGradient(hex) : undefined),
            }
          : {}),
        ...(resolvedType === "bar"
          ? {
              barMaxWidth: 34,
              itemStyle: {
                borderRadius: [6, 6, 1, 1],
                color: makeBarGradient(hex),
                ...(item.itemStyle as object),
              },
            }
          : {}),
      };
    }),
  };
}

export default function EChartsRenderer({ option, style, className }: EChartsRendererProps) {
  const normalizedOption = useMemo(() => normalizeOption(option), [option]);

  return (
    <ReactECharts
      option={normalizedOption}
      notMerge={true}
      lazyUpdate={true}
      style={{ width: "100%", height: "300px", ...style }}
      className={className}
    />
  );
}
