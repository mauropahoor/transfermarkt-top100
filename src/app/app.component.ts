import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import {
  NavigationEnd,
  Router,
  RouterLink,
  RouterLinkActive,
  RouterOutlet,
} from '@angular/router';
import { catchError, filter, map, of, startWith } from 'rxjs';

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
  host: {
    '(document:keydown.escape)': 'closeMenu()',
  },
})
export class AppComponent {
  private readonly api = inject(TmApiService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  readonly theme = inject(ThemeService);
  readonly menuOpen = signal<boolean>(false);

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

  constructor() {
    this.router.events
      .pipe(
        filter((event): event is NavigationEnd => event instanceof NavigationEnd),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(() => {
        this.menuOpen.set(false);
      });
  }

  toggleMenu(): void {
    this.menuOpen.update((open) => !open);
  }

  closeMenu(): void {
    if (this.menuOpen()) {
      this.menuOpen.set(false);
    }
  }
}
