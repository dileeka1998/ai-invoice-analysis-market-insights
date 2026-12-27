import { Injectable } from '@nestjs/common';
import { DataSource } from 'typeorm';
import type { Workspace, WorkspaceSummary } from './workspace';

export abstract class WorkspaceRepository {
  abstract insert(owner: string, item: Workspace): Promise<void>;
  abstract list(owner: string): Promise<WorkspaceSummary[]>;
  abstract find(owner: string, id: string): Promise<Workspace | undefined>;
  abstract remove(owner: string, id: string): Promise<boolean>;
}

@Injectable()
export class MysqlWorkspaces extends WorkspaceRepository {
  constructor(private readonly db: DataSource) { super(); }

  async insert(owner: string, item: Workspace) {
    await this.db.query(`INSERT INTO analytics_workspaces (id, owner_id, name, saved_at, snapshot)
      VALUES (?, ?, ?, ?, ?)`, [item.id, owner, item.name, new Date(item.savedAt), JSON.stringify(item.snapshot)]);
  }

  async list(owner: string) {
    const rows = await this.db.query<{ id: string; name: string; savedAt: Date }[]>(`SELECT id, name, saved_at AS savedAt FROM analytics_workspaces
      WHERE owner_id = ? ORDER BY saved_at DESC, id DESC`, [owner]);
    return rows.map(item => ({ ...item, savedAt: item.savedAt.toISOString() }));
  }

  async find(owner: string, id: string) {
    const [item] = await this.db.query<(Omit<Workspace, 'savedAt'> & { savedAt: Date })[]>(`SELECT id, name, saved_at AS savedAt, snapshot
      FROM analytics_workspaces WHERE owner_id = ? AND id = ?`, [owner, id]);
    return item && { ...item, savedAt: item.savedAt.toISOString() };
  }

  async remove(owner: string, id: string) {
    const result = await this.db.query('DELETE FROM analytics_workspaces WHERE owner_id = ? AND id = ?', [owner, id]);
    return result.affectedRows === 1;
  }
}

export class MemoryWorkspaces extends WorkspaceRepository {
  private readonly items = new Map<string, Map<string, Workspace>>();

  async insert(owner: string, item: Workspace) {
    const records = this.items.get(owner) ?? new Map<string, Workspace>();
    records.set(item.id, structuredClone(item));
    this.items.set(owner, records);
  }

  async list(owner: string) {
    return [...(this.items.get(owner)?.values() ?? [])].reverse()
      .map(({ id, name, savedAt }) => ({ id, name, savedAt }));
  }

  async find(owner: string, id: string) {
    return structuredClone(this.items.get(owner)?.get(id));
  }

  async remove(owner: string, id: string) {
    return this.items.get(owner)?.delete(id) ?? false;
  }
}
