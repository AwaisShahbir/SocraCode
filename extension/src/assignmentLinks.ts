import type { Assignment } from './types';

/** The part of VS Code's storage that is needed here. */
export interface LinkStorage {
  get<T>(key: string, fallback: T): T;
  update(key: string, value: unknown): Thenable<void>;
}

const STORAGE_KEY = 'socracode.assignments';

/** Remembers which file belongs to which assignment, also after VS Code restarts. */
export class AssignmentLinks {
  constructor(private readonly storage: LinkStorage) {}

  private all(): Record<string, Assignment> {
    return this.storage.get<Record<string, Assignment>>(STORAGE_KEY, {});
  }

  get(file: string): Assignment | null {
    return this.all()[file] ?? null;
  }

  async set(file: string, assignment: Assignment): Promise<void> {
    await this.storage.update(STORAGE_KEY, { ...this.all(), [file]: assignment });
  }

  async remove(file: string): Promise<void> {
    const { [file]: _removed, ...rest } = this.all();
    await this.storage.update(STORAGE_KEY, rest);
  }

  /** The instructor may have changed an assignment since the file was linked. */
  async refresh(current: Assignment[]): Promise<void> {
    const byId = new Map(current.map((item) => [item.id, item]));
    const updated = Object.entries(this.all()).map(([file, old]) => [file, byId.get(old.id) ?? old] as const);
    await this.storage.update(STORAGE_KEY, Object.fromEntries(updated));
  }
}
