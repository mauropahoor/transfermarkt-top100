import { DecimalPipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  computed,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { Subject, catchError, map, of, startWith, switchMap, timer } from 'rxjs';

import {
  AuditReportResponse,
  MacroPosition,
  SeasonSummary,
} from '../../core/models/api.models';
import { TmApiService } from '../../core/services/tm-api.service';
import { COMPONENT_LABELS } from '../../core/utils/score-breakdown';
import { KatexBlockComponent } from '../../shared/components/katex-block.component';
import { PositionTagComponent } from '../../shared/components/position-tag.component';
import { TmSourceLinksComponent } from '../../shared/components/tm-source-links.component';
import { EurPipe } from '../../shared/pipes/format.pipes';
import { PerformanceCalcComponent } from './components/performance-calc.component';

interface AuditState {
  status: 'loading' | 'ready' | 'error';
  data: AuditReportResponse | null;
  error: string | null;
}

interface PositionWeightRow {
  position: MacroPosition;
  component: string;
  label: string;
  percent: number;
}

@Component({
  selector: 'tm-audit-page',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    DecimalPipe,
    RouterLink,
    KatexBlockComponent,
    PositionTagComponent,
    TmSourceLinksComponent,
    PerformanceCalcComponent,
    EurPipe,
  ],
  templateUrl: './audit-page.component.html',
})
export class AuditPageComponent {
  private readonly api = inject(TmApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly auditState = toSignal(
    this.api.getAudit().pipe(
      map((data): AuditState => ({ status: 'ready', data, error: null })),
      startWith<AuditState>({ status: 'loading', data: null, error: null }),
      catchError(() =>
        of<AuditState>({
          status: 'error',
          data: null,
          error: 'Não foi possível carregar o relatório de auditoria em /api/analytics/audit.',
        }),
      ),
    ),
    { initialValue: { status: 'loading', data: null, error: null } },
  );

  private readonly summary = toSignal(this.api.getSummary().pipe(catchError(() => of(null))), {
    initialValue: null,
  });

  readonly copiedKey = signal<'parquet' | 'csv' | null>(null);
  private readonly copyResetTrigger$ = new Subject<void>();

  readonly formulaMain =
    '\\text{performance\\_score} = \\sum_{i} w_i \\cdot \\Phi(z_i), \\quad ' +
    '\\Phi(z) = \\frac{1}{2}\\left(1 + \\operatorname{erf}\\!\\left(\\frac{z}{\\sqrt{2}}\\right)\\right)';

  readonly formulaShrinkage =
    'x_{\\text{efetivo}} = \\frac{m \\cdot x + (900 - m) \\cdot \\mu}{900} \\quad (0 < m < 900)';

  readonly audit = computed<AuditReportResponse | null>(() => this.auditState().data);

  readonly formattedGeneratedAt = computed<string>(() => {
    const raw = this.audit()?.generated_at_utc;
    return raw ? `${raw.slice(0, 19).replace('T', ' ')} UTC` : '—';
  });

  readonly parquetSizeLabel = computed<string>(() =>
    this.formatKb(this.audit()?.parquet_size_bytes),
  );
  readonly csvSizeLabel = computed<string>(() => this.formatKb(this.audit()?.csv_size_bytes));

  readonly fullPerformanceSeasons = computed<SeasonSummary[]>(() =>
    (this.summary()?.seasons ?? [])
      .filter((s) => s.dataset_tier === 'full_performance')
      .slice()
      .reverse(),
  );

  readonly positionWeightRows = computed<PositionWeightRow[]>(() => {
    const weights = this.audit()?.default_position_weights ?? {};
    const order: readonly MacroPosition[] = ['FWD', 'MID', 'DEF', 'GK'];
    const rows: PositionWeightRow[] = [];

    for (const pos of order) {
      const comps = weights[pos];
      if (!comps) {
        continue;
      }
      for (const [comp, w] of Object.entries(comps)) {
        rows.push({
          position: pos,
          component: comp,
          label: COMPONENT_LABELS[comp] ?? comp,
          percent: w * 100,
        });
      }
    }
    return rows;
  });

  constructor() {
    this.copyResetTrigger$
      .pipe(
        switchMap(() => timer(2000)),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(() => {
        this.copiedKey.set(null);
      });
  }

  copyHash(key: 'parquet' | 'csv', value: string): void {
    if (typeof navigator === 'undefined' || !navigator.clipboard) {
      return;
    }
    void navigator.clipboard.writeText(value).then(() => {
      this.copiedKey.set(key);
      this.copyResetTrigger$.next();
    });
  }

  private formatKb(bytes: number | null | undefined): string {
    if (!bytes) {
      return '—';
    }
    return `${(bytes / 1024).toFixed(1).replace('.', ',')} KB`;
  }
}
