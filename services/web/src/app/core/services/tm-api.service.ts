import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, shareReplay } from 'rxjs';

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
} from '../models/api.models';
import { seasonToSlug } from '../utils/formatters';

@Injectable({ providedIn: 'root' })
export class TmApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = '/api';

  private health$?: Observable<HealthResponse>;
  private filters$?: Observable<FilterOptionsResponse>;
  private summary$?: Observable<AnalyticsSummaryResponse>;
  private audit$?: Observable<AuditReportResponse>;
  private seasons$?: Observable<SeasonSummary[]>;

  getHealth(): Observable<HealthResponse> {
    if (!this.health$) {
      this.health$ = this.http
        .get<HealthResponse>(`${this.baseUrl}/health`)
        .pipe(shareReplay(1));
    }
    return this.health$;
  }

  getSeasons(): Observable<SeasonSummary[]> {
    if (!this.seasons$) {
      this.seasons$ = this.http
        .get<SeasonSummary[]>(`${this.baseUrl}/seasons`)
        .pipe(shareReplay(1));
    }
    return this.seasons$;
  }

  getFilters(): Observable<FilterOptionsResponse> {
    if (!this.filters$) {
      this.filters$ = this.http
        .get<FilterOptionsResponse>(`${this.baseUrl}/analytics/filters`)
        .pipe(shareReplay(1));
    }
    return this.filters$;
  }

  getSummary(): Observable<AnalyticsSummaryResponse> {
    if (!this.summary$) {
      this.summary$ = this.http
        .get<AnalyticsSummaryResponse>(`${this.baseUrl}/analytics/summary`)
        .pipe(shareReplay(1));
    }
    return this.summary$;
  }

  getAudit(): Observable<AuditReportResponse> {
    if (!this.audit$) {
      this.audit$ = this.http
        .get<AuditReportResponse>(`${this.baseUrl}/analytics/audit`)
        .pipe(shareReplay(1));
    }
    return this.audit$;
  }

  getSeasonTop100(
    seasonOrSlug: string,
    query: SeasonTop100Query = {},
  ): Observable<SeasonTop100Response> {
    const slug = seasonToSlug(seasonOrSlug);
    let params = new HttpParams();

    if (query.macro_position) {
      params = params.set('macro_position', query.macro_position);
    }
    if (query.nationality) {
      params = params.set('nationality', query.nationality);
    }
    if (query.club && query.club.trim()) {
      params = params.set('club', query.club.trim());
    }
    if (query.competition && query.competition.trim()) {
      params = params.set('competition', query.competition.trim());
    }
    if (query.min_age !== null && query.min_age !== undefined) {
      params = params.set('min_age', String(query.min_age));
    }
    if (query.max_age !== null && query.max_age !== undefined) {
      params = params.set('max_age', String(query.max_age));
    }
    if (query.sort_by) {
      params = params.set('sort_by', query.sort_by);
    }
    if (query.sort_order) {
      params = params.set('sort_order', query.sort_order);
    }
    if (query.limit !== undefined) {
      params = params.set('limit', String(query.limit));
    }

    return this.http.get<SeasonTop100Response>(`${this.baseUrl}/seasons/${slug}/top100`, {
      params,
    });
  }

  searchPlayers(query: string, limit = 25): Observable<PlayerSearchItem[]> {
    const params = new HttpParams().set('q', query.trim()).set('limit', String(limit));
    return this.http.get<PlayerSearchItem[]>(`${this.baseUrl}/players/search`, { params });
  }

  getPlayerHistory(playerId: number): Observable<PlayerHistoryResponse> {
    return this.http.get<PlayerHistoryResponse>(`${this.baseUrl}/players/${playerId}/history`);
  }

  clearCache(): void {
    this.health$ = undefined;
    this.filters$ = undefined;
    this.summary$ = undefined;
    this.audit$ = undefined;
    this.seasons$ = undefined;
  }
}
