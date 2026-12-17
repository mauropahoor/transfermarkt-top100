import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    redirectTo: 'top100',
  },
  {
    path: 'top100',
    title: 'Top 100 por Temporada · Transfermarkt',
    loadComponent: () =>
      import('./features/top100/top100-page.component').then((m) => m.Top100PageComponent),
  },
  {
    path: 'top100/:seasonSlug',
    title: 'Top 100 por Temporada · Transfermarkt',
    loadComponent: () =>
      import('./features/top100/top100-page.component').then((m) => m.Top100PageComponent),
  },
  {
    path: 'evolucao',
    title: 'Evolução Histórica · Transfermarkt',
    loadComponent: () =>
      import('./features/evolution/evolution-page.component').then(
        (m) => m.EvolutionPageComponent,
      ),
  },
  {
    path: 'jogadores',
    title: 'Trajetória do Jogador · Transfermarkt',
    loadComponent: () =>
      import('./features/player/player-page.component').then((m) => m.PlayerPageComponent),
  },
  {
    path: 'jogadores/:playerId',
    title: 'Trajetória do Jogador · Transfermarkt',
    loadComponent: () =>
      import('./features/player/player-page.component').then((m) => m.PlayerPageComponent),
  },
  {
    path: 'auditoria',
    title: 'Metodologia, Auditoria & Veracidade · Transfermarkt',
    loadComponent: () =>
      import('./features/audit/audit-page.component').then((m) => m.AuditPageComponent),
  },
  {
    path: '**',
    redirectTo: 'top100',
  },
];
