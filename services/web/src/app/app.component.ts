import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { catchError, map, of, startWith } from 'rxjs';

import { HealthResponse } from './core/models/api.models';
import { ThemeService } from './core/services/theme.service';
import { TmApiService } from './core/services/tm-api.service';

interface NavSection {
  index: string;
  label: string;
  path: string;
}

interface HealthState {
  status: 'loading' | 'ready' | 'error';
  data: HealthResponse | null;
  error: string | null;
}

@Component({
  selector: 'tm-root',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  templateUrl: './app.component.html',
})
export class AppComponent {
  private readonly api = inject(TmApiService);
  readonly theme = inject(ThemeService);

  readonly navSections: readonly NavSection[] = [
    { index: '01', label: 'Top 100', path: '/top100' },
    { index: '02', label: 'Evolução', path: '/evolucao' },
    { index: '03', label: 'Jogadores', path: '/jogadores' },
    { index: '04', label: 'Metodologia e Auditoria', path: '/auditoria' },
  ];

  readonly healthState = toSignal(
    this.api.getHealth().pipe(
      map((data): HealthState => ({ status: 'ready', data, error: null })),
      startWith<HealthState>({ status: 'loading', data: null, error: null }),
      catchError(() =>
        of<HealthState>({
          status: 'error',
          data: null,
          error: 'Não foi possível consultar /api/health. Verifique o serviço api.',
        }),
      ),
    ),
    { initialValue: { status: 'loading', data: null, error: null } },
  );
}
