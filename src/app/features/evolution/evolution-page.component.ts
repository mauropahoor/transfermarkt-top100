import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import type { EChartsOption } from 'echarts';
import { catchError, map, of, startWith } from 'rxjs';

import { ChartTheme } from '../../core/constants/theme';
import {
  AnalyticsSummaryResponse,
  CountItem,
  MacroPosition,
  SeasonSummary,
} from '../../core/models/api.models';
import { ThemeService } from '../../core/services/theme.service';
import { TmApiService } from '../../core/services/tm-api.service';
import { ViewportService } from '../../core/services/viewport.service';
import { PositionStyle, formatEur } from '../../core/utils/formatters';
import { EchartBoxComponent } from '../../shared/components/echart-box.component';
import { DecimalBrPipe, EurPipe } from '../../shared/pipes/format.pipes';

interface SummaryState {
  status: 'loading' | 'ready' | 'error';
  data: AnalyticsSummaryResponse | null;
  error: string | null;
}

interface PositionDistributionRow {
  code: string;
  label: string;
  color: string;
  count: number;
  sharePercent: string;
  avgMarketValue: number;
}

@Component({
  selector: 'tm-evolution-page',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, EchartBoxComponent, EurPipe, DecimalBrPipe],
  templateUrl: './evolution-page.component.html',
})
export class EvolutionPageComponent {
  private readonly api = inject(TmApiService);
  private readonly theme = inject(ThemeService);
  private readonly viewport = inject(ViewportService);

  readonly isCompact = this.viewport.isCompact;

  readonly summaryState = toSignal(
    this.api.getSummary().pipe(
      map((data): SummaryState => ({ status: 'ready', data, error: null })),
      startWith<SummaryState>({ status: 'loading', data: null, error: null }),
      catchError(() =>
        of<SummaryState>({
          status: 'error',
          data: null,
          error: 'Não foi possível carregar o resumo histórico em /api/analytics/summary.',
        }),
      ),
    ),
    { initialValue: { status: 'loading', data: null, error: null } },
  );

  readonly summary = computed<AnalyticsSummaryResponse | null>(() => this.summaryState().data);
  readonly firstSeason = computed<SeasonSummary | null>(() => this.summary()?.seasons[0] ?? null);
  readonly lastSeason = computed<SeasonSummary | null>(() => {
    const seasons = this.summary()?.seasons ?? [];
    return seasons.length > 0 ? seasons[seasons.length - 1] : null;
  });
  readonly reversedSeasons = computed<SeasonSummary[]>(() =>
    [...(this.summary()?.seasons ?? [])].reverse(),
  );

  readonly valueGrowthLabel = computed<string>(() => {
    const first = this.firstSeason()?.avg_market_value_eur;
    const last = this.lastSeason()?.avg_market_value_eur;
    if (!first || !last) {
      return '—';
    }
    const pct = ((last - first) / first) * 100;
    return `+${pct.toFixed(0)}% (${(last / first).toFixed(2).replace('.', ',')}x)`;
  });

  readonly positionRows = computed<PositionDistributionRow[]>(() => {
    const s = this.summary();
    const chartTheme = this.theme.chartTheme();
    const posMeta = this.theme.positionMeta();
    if (!s || s.total_rows === 0) {
      return [];
    }
    return s.macro_positions.map((item) => {
      const meta = this.resolvePosition(item.label, posMeta);
      return {
        code: item.label,
        label: meta?.label ?? item.label,
        color: meta?.color ?? chartTheme.axisSecondaryLabel,
        count: item.count,
        sharePercent: ((item.count / s.total_rows) * 100).toFixed(1),
        avgMarketValue: item.avg_market_value_eur,
      };
    });
  });

  readonly inflationChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const compact = this.isCompact();
    const seasons = this.summary()?.seasons ?? [];
    const labels = seasons.map((s) => s.season);
    const maxVals = seasons.map((s) => Number((s.max_market_value_eur / 1_000_000).toFixed(1)));
    const avgVals = seasons.map((s) => Number((s.avg_market_value_eur / 1_000_000).toFixed(1)));
    const medVals = seasons.map((s) => Number((s.median_market_value_eur / 1_000_000).toFixed(1)));

    return {
      backgroundColor: 'transparent',
      grid: {
        left: compact ? 8 : 12,
        right: compact ? 12 : 20,
        top: 28,
        bottom: compact ? 44 : 40,
        containLabel: true,
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: chartTheme.tooltipBg,
        borderColor: chartTheme.tooltipBorder,
        textStyle: {
          color: chartTheme.tooltipText,
          fontSize: 12,
          fontFamily: chartTheme.fontSans,
        },
        valueFormatter: (v: unknown) => `€ ${Number(v).toFixed(1).replace('.', ',')} M`,
      },
      xAxis: {
        type: 'category',
        data: labels,
        axisLine: { lineStyle: { color: chartTheme.axisLine } },
        axisLabel: {
          color: chartTheme.axisSecondaryLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: compact ? 9 : 10,
          rotate: compact ? 45 : 35,
          interval: compact ? 2 : 'auto',
          hideOverlap: true,
        },
      },
      yAxis: {
        type: 'value',
        splitNumber: compact ? 4 : 5,
        splitLine: { lineStyle: { color: chartTheme.splitLine } },
        axisLabel: {
          color: chartTheme.axisLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: compact ? 10 : 11,
          formatter: (v: number) => `€${v}M`,
        },
      },
      series: [
        {
          name: 'Top 1',
          type: 'line',
          data: maxVals,
          symbolSize: compact ? 5 : 6,
          lineStyle: { color: chartTheme.seriesDanger, width: 2 },
          itemStyle: { color: chartTheme.seriesDanger },
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: chartTheme.axisLabel, type: 'dashed', width: 1.5 },
            label: {
              formatter: compact ? '2017/18' : 'Início 2017/18 (Score)',
              color: chartTheme.axisSecondaryLabel,
              fontFamily: chartTheme.fontMono,
              fontSize: compact ? 9 : 10,
              position: 'insideEndTop',
            },
            data: [{ xAxis: '2017/18' }],
          },
        },
        {
          name: 'Média Top 100',
          type: 'line',
          data: avgVals,
          symbolSize: compact ? 5 : 7,
          lineStyle: { color: chartTheme.seriesPrimary, width: 2.5 },
          itemStyle: { color: chartTheme.seriesPrimary },
        },
        {
          name: 'Mediana Top 100',
          type: 'line',
          data: medVals,
          symbolSize: compact ? 4 : 5,
          lineStyle: { color: chartTheme.seriesAccent, width: 2, type: 'dashed' },
          itemStyle: { color: chartTheme.seriesAccent },
        },
      ],
    };
  });

  readonly ageChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const compact = this.isCompact();
    const seasons = this.summary()?.seasons ?? [];
    return {
      backgroundColor: 'transparent',
      grid: {
        left: compact ? 8 : 12,
        right: compact ? 12 : 16,
        top: 20,
        bottom: compact ? 44 : 40,
        containLabel: true,
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        backgroundColor: chartTheme.tooltipBg,
        borderColor: chartTheme.tooltipBorder,
        textStyle: { color: chartTheme.tooltipText, fontSize: 12 },
        valueFormatter: (v: unknown) => `${Number(v).toFixed(2).replace('.', ',')} anos`,
      },
      xAxis: {
        type: 'category',
        data: seasons.map((s) => s.season),
        axisLine: { lineStyle: { color: chartTheme.axisLine } },
        axisLabel: {
          color: chartTheme.axisSecondaryLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: compact ? 9 : 10,
          rotate: compact ? 45 : 35,
          interval: compact ? 2 : 'auto',
          hideOverlap: true,
        },
      },
      yAxis: {
        type: 'value',
        min: 23.5,
        max: 26.8,
        splitNumber: compact ? 4 : 5,
        splitLine: { lineStyle: { color: chartTheme.splitLine } },
        axisLabel: {
          color: chartTheme.axisLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: compact ? 10 : 11,
          formatter: (v: number) => v.toFixed(1),
        },
      },
      series: [
        {
          name: 'Idade média',
          type: 'line',
          data: seasons.map((s) => s.avg_age ?? 0),
          symbolSize: compact ? 5 : 7,
          lineStyle: { color: chartTheme.seriesInfo, width: 2.5 },
          itemStyle: { color: chartTheme.seriesInfo },
          areaStyle: { color: chartTheme.seriesInfoArea },
        },
      ],
    };
  });

  readonly positionChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const compact = this.isCompact();
    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        confine: true,
        backgroundColor: chartTheme.tooltipBg,
        borderColor: chartTheme.tooltipBorder,
        textStyle: { color: chartTheme.tooltipText, fontSize: 12 },
        formatter: '{b}: {c} ({d}%)',
      },
      series: [
        {
          type: 'pie',
          radius: compact ? ['44%', '70%'] : ['52%', '82%'],
          avoidLabelOverlap: true,
          label: {
            color: chartTheme.axisCategoryLabel,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 10 : 11,
            formatter: '{b} {d}%',
          },
          itemStyle: { borderColor: chartTheme.pieBorder, borderWidth: 2 },
          data: this.positionRows().map((p) => ({
            name: p.code,
            value: p.count,
            itemStyle: { color: p.color },
          })),
        },
      ],
    };
  });

  readonly nationalitiesChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const items = [...(this.summary()?.top_nationalities ?? [])].reverse();
    return this.buildHorizontalBarOption(items, chartTheme.seriesTeal, chartTheme, this.isCompact());
  });

  readonly clubsChartOption = computed<EChartsOption>(() => {
    const chartTheme = this.theme.chartTheme();
    const items = [...(this.summary()?.top_clubs ?? [])].reverse();
    return this.buildHorizontalBarOption(items, chartTheme.seriesInfo, chartTheme, this.isCompact());
  });

  private resolvePosition(
    code: string,
    posMeta: Record<MacroPosition, PositionStyle>,
  ): PositionStyle | null {
    if (code === 'FWD' || code === 'MID' || code === 'DEF' || code === 'GK') {
      return posMeta[code as MacroPosition];
    }
    return null;
  }

  private buildHorizontalBarOption(
    items: CountItem[],
    barColor: string,
    chartTheme: ChartTheme,
    compact: boolean,
  ): EChartsOption {
    return {
      backgroundColor: 'transparent',
      grid: {
        left: compact ? 8 : 12,
        right: compact ? 36 : 48,
        top: 10,
        bottom: 24,
        containLabel: true,
      },
      tooltip: {
        trigger: 'axis',
        confine: true,
        axisPointer: { type: 'shadow' },
        backgroundColor: chartTheme.tooltipBg,
        borderColor: chartTheme.tooltipBorder,
        textStyle: { color: chartTheme.tooltipText, fontSize: 12 },
        formatter: (params: unknown) => {
          const arr = Array.isArray(params) ? params : [params];
          const first = arr[0] as { dataIndex?: number } | undefined;
          const item = items[first?.dataIndex ?? -1];
          if (!item) {
            return '';
          }
          return (
            `<b>${item.label}</b><br/>` +
            `Aparições no Top 100: <b>${item.count}</b><br/>` +
            `Valor médio: <b>${formatEur(item.avg_market_value_eur)}</b>`
          );
        },
      },
      xAxis: {
        type: 'value',
        splitNumber: compact ? 3 : 5,
        splitLine: { lineStyle: { color: chartTheme.splitLine } },
        axisLabel: {
          color: chartTheme.axisLabel,
          fontFamily: chartTheme.fontMono,
          fontSize: compact ? 10 : 11,
          hideOverlap: true,
        },
      },
      yAxis: {
        type: 'category',
        data: items.map((i) => i.label),
        axisLine: { lineStyle: { color: chartTheme.axisLine } },
        axisTick: { show: false },
        axisLabel: {
          color: chartTheme.axisCategoryLabel,
          fontFamily: chartTheme.fontSans,
          fontSize: compact ? 11 : 12,
          width: compact ? 92 : 140,
          overflow: 'truncate',
        },
      },
      series: [
        {
          type: 'bar',
          barWidth: compact ? 13 : 15,
          data: items.map((i) => i.count),
          itemStyle: { color: barColor },
          label: {
            show: true,
            position: 'right',
            color: chartTheme.axisSecondaryLabel,
            fontFamily: chartTheme.fontMono,
            fontSize: compact ? 10 : 11,
          },
        },
      ],
    };
  }
}
