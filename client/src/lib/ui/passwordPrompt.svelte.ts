interface Question {
  name: string;
  wrong: boolean;
  answer: (password: string | null) => void;
}

/** The one dialog of the window that asks for the password of a file. */
class PasswordPrompt {
  question = $state.raw<Question | null>(null);

  ask(name: string, wrong: boolean, leaving?: AbortSignal): Promise<string | null> {
    this.question?.answer(null);
    return new Promise((resolve) => {
      const question: Question = {
        name,
        wrong,
        answer: (password) => {
          if (this.question === question) this.question = null;
          resolve(password);
        },
      };
      this.question = question;
      leaving?.addEventListener("abort", () => question.answer(null), { once: true });
    });
  }
}

export const passwordPrompt = new PasswordPrompt();
