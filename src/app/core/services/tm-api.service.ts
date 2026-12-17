import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map, shareReplay, switchMap, throwError, of } from 'rxjs';

import {
  AnalyticsSummaryResponse,
  AuditReportResponse,
  FilterOptionsResponse,
  HealthResponse,
  PlayerHistoryResponse,
  PlayerSearchItem,
  SeasonSummary,
  SeasonTop100Query,
  SeasonTop100Response,
  Top100Player,
} from '../models/api.models';
import {
  buildPlayerHistory,
  querySeasonTop100,
  searchPlayersInDataset,
} from '../utils/static-query';

/**
 * Implementação estática (GitHub Pages / zero backend) do serviço de dados.
 * Consome o snapshot JSON gerado a partir do contrato Gold v1.1.0 em `public/data/`
 * e executa filtros, ordenação e busca em memória no navegador.
 */
@Injectable({ providedIn: 'root' })
export class TmApiService {
  private readonly http = inject(HttpClient);
  private readonly dataDir = './data';

  private health$?: Observable<HealthResponse>;
  private filters$?: Observable<FilterOptionsResponse>;
  private summary$?: Observable<AnalyticsSummaryResponse>;
  private audit$?: Observable<AuditReportResponse>;
  private seasons$?: Observable<SeasonSummary[]>;
  private players$?: Observable<Top100Player[]>;

  private getAllPlayers(): Observable<Top100Player[]> {
    if (!this.players$) {
      this.players$ = this.http
        .get<Top100Player[]>(`${this.dataDir}/players.json`)
        .pipe(shareReplay(1));
    }
    return this.players$;
  }

  getHealth(): Observable<HealthResponse> {
    if (!this.health$) {
      this.health$ = this.http
        .get<HealthResponse>(`${this.dataDir}/health.json`)
        .pipe(shareReplay(1));
    }
    return this.health$;
  }

  getSeasons(): Observable<SeasonSummary[]> {
    if (!this.seasons$) {
      this.seasons$ = this.http
        .get<SeasonSummary[]>(`${this.dataDir}/seasons.json`)
        .pipe(shareReplay(1));
    }
    return this.seasons$;
  }

  getFilters(): Observable<FilterOptionsResponse> {
    if (!this.filters$) {
      this.filters$ = this.http
        .get<FilterOptionsResponse>(`${this.dataDir}/filters.json`)
        .pipe(shareReplay(1));
    }
    return this.filters$;
  }

  getSummary(): Observable<AnalyticsSummaryResponse> {
    if (!this.summary$) {
      this.summary$ = this.http
        .get<AnalyticsSummaryResponse>(`${this.dataDir}/summary.json`)
        .pipe(shareReplay(1));
    }
    return this.summary$;
  }

  getAudit(): Observable<AuditReportResponse> {
    if (!this.audit$) {
      this.audit$ = this.http
        .get<AuditReportResponse>(`${this.dataDir}/audit.json`)
        .pipe(shareReplay(1));
    }
    return this.audit$;
  }

  getSeasonTop100(
    seasonOrSlug: string,
    query: SeasonTop100Query = {},
  ): Observable<SeasonTop100Response> {
    return this.getAllPlayers().pipe(
      switchMap((rows) => {
        const result = querySeasonTop100(rows, seasonOrSlug, query);
        if (!result) {
          return throwError(
            () =>
              new HttpErrorResponse({
                status: 404,
                statusText: 'Not Found',
                error: { detail: `Temporada '${seasonOrSlug}' não encontrada.` },
              }),
          );
        }
        return of(result);
      }),
    );
  }

  searchPlayers(query: string, limit = 25): Observable<PlayerSearchItem[]> {
    return this.getAllPlayers().pipe(
      map((rows) => searchPlayersInDataset(rows, query, limit)),
    );
  }

  getPlayerHistory(playerId: number): Observable<PlayerHistoryResponse> {
    return this.getAllPlayers().pipe(
      switchMap((rows) => {
        const history = buildPlayerHistory(rows, playerId);
        if (!history) {
          return throwError(
            () =>
              new HttpErrorResponse({
                status: 404,
                statusText: 'Not Found',
                error: { detail: `Jogador player_id=${playerId} não encontrado no Top 100.` },
              }),
          );
        }
        return of(history);
      }),
    );
  }

  clearCache(): void {
    this.health$ = undefined;
    this.filters$ = undefined;
    this.summary$ = undefined;
    this.audit$ = undefined;
    this.seasons$ = undefined;
    this.players$ = undefined;
  }
}
