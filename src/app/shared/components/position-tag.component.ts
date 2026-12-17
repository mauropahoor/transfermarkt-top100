import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';

import { MacroPosition } from '../../core/models/api.models';
import { ThemeService } from '../../core/services/theme.service';
import { PositionStyle } from '../../core/utils/formatters';

@Component({
  selector: 'tm-position-tag',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (meta(); as m) {
      <span
        class="inline-block border-l-2 px-1.5 py-0.5 font-mono-data text-[11px] font-medium tracking-wide"
        [style.border-left-color]="m.color"
        [style.background-color]="m.tintBg"
        [style.color]="m.color"
        [title]="m.label"
      >
        {{ m.code }}
      </span>
    } @else {
      <span class="font-mono-data text-xs text-muted">—</span>
    }
  `,
})
export class PositionTagComponent {
  private readonly theme = inject(ThemeService);

  readonly position = input<MacroPosition | null | undefined>(null);
  readonly meta = computed<PositionStyle | null>(() => {
    const pos = this.position();
    return pos ? this.theme.positionMeta()[pos] : null;
  });
}
