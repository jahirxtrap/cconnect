interface Question {
  name: string;
  wrong: boolean;
  answer: (password: string | null) => void;
}

/** The one dialog of the window that asks for the password of a file. */
class PasswordPrompt {
  question = $state.raw<Question | null>(null);

  ask(name: string, wrong: boolean): Promise<string | null> {
    this.question?.answer(null);
    return new Promise((resolve) => {
      this.question = {
        name,
        wrong,
        answer: (password) => {
          this.question = null;
          resolve(password);
        },
      };
    });
  }
}

export const passwordPrompt = new PasswordPrompt();
