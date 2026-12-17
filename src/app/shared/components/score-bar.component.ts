import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

@Component({
  selector: 'tm-score-bar',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (score() !== null && score() !== undefined) {
      <div class="inline-flex items-center gap-2.5">
        <div class="h-[3px] w-14 bg-track">
          <div class="h-full bg-accent" [style.width.%]="percent()"></div>
        </div>
        <span class="font-mono-data text-xs font-medium text-ink">{{ formatted() }}</span>
      </div>
    } @else {
      <span class="font-mono-data text-xs text-muted">—</span>
    }
  `,
})
export class ScoreBarComponent {
  readonly score = input<number | null | undefined>(null);
  readonly digits = input<number>(3);

  readonly percent = computed(() => {
    const val = this.score();
    if (val === null || val === undefined) {
      return 0;
    }
    return Math.max(0, Math.min(100, val * 100));
  });

  readonly formatted = computed(() => {
    const val = this.score();
    if (val === null || val === undefined) {
      return '—';
    }
    return val.toFixed(this.digits());
  });
}
