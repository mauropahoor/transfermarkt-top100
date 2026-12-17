import {
  AfterViewInit,
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  effect,
  input,
  viewChild,
} from '@angular/core';
import katex from 'katex';

@Component({
  selector: 'tm-katex-block',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div
      #formulaHost
      class="max-w-full overflow-x-auto border border-rule bg-surface px-3 py-3 text-center sm:px-5 sm:py-4"
    ></div>
  `,
})
export class KatexBlockComponent implements AfterViewInit {
  readonly expression = input.required<string>();
  readonly displayMode = input<boolean>(true);

  private readonly hostRef = viewChild.required<ElementRef<HTMLDivElement>>('formulaHost');
  private viewReady = false;

  constructor() {
    effect(() => {
      const expr = this.expression();
      const display = this.displayMode();
      if (this.viewReady) {
        this.renderFormula(expr, display);
      }
    });
  }

  ngAfterViewInit(): void {
    this.viewReady = true;
    this.renderFormula(this.expression(), this.displayMode());
  }

  private renderFormula(expr: string, displayMode: boolean): void {
    katex.render(expr, this.hostRef().nativeElement, {
      displayMode,
      throwOnError: false,
    });
  }
}
