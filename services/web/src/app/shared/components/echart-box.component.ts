import {
  AfterViewInit,
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  OnDestroy,
  effect,
  input,
  viewChild,
} from '@angular/core';
import * as echarts from 'echarts';
import type { ECharts, EChartsOption } from 'echarts';

@Component({
  selector: 'tm-echart-box',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div
      #chartHost
      class="w-full"
      [style.height.px]="height()"
      role="img"
      [attr.aria-label]="ariaLabel()"
    ></div>
  `,
})
export class EchartBoxComponent implements AfterViewInit, OnDestroy {
  readonly option = input.required<EChartsOption>();
  readonly height = input<number>(420);
  readonly ariaLabel = input<string>('Gráfico interativo');

  private readonly hostRef = viewChild.required<ElementRef<HTMLDivElement>>('chartHost');
  private chartInstance: ECharts | null = null;
  private resizeObserver: ResizeObserver | null = null;

  constructor() {
    effect(() => {
      const opt = this.option();
      if (this.chartInstance) {
        this.chartInstance.setOption(opt, { notMerge: true });
      }
    });
  }

  ngAfterViewInit(): void {
    const el = this.hostRef().nativeElement;
    this.chartInstance = echarts.init(el, undefined, { renderer: 'svg' });
    this.chartInstance.setOption(this.option(), { notMerge: true });

    if (typeof ResizeObserver !== 'undefined') {
      this.resizeObserver = new ResizeObserver(() => {
        this.chartInstance?.resize();
      });
      this.resizeObserver.observe(el);
    }
  }

  ngOnDestroy(): void {
    this.resizeObserver?.disconnect();
    this.chartInstance?.dispose();
    this.chartInstance = null;
  }
}
