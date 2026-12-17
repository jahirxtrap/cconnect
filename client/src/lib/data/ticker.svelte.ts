export class Ticker {
  now = $state(Date.now());

  constructor(every: number, active: () => boolean = () => true) {
    $effect(() => {
      if (!active()) return;
      this.now = Date.now();
      const timer = setInterval(() => (this.now = Date.now()), every);
      return () => clearInterval(timer);
    });
  }
}
