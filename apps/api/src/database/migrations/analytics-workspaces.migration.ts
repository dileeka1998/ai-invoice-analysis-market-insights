import { MigrationInterface, QueryRunner } from 'typeorm';

export class AnalyticsWorkspaces1765584000005 implements MigrationInterface {
  async up(db: QueryRunner) {
    await db.query(`CREATE TABLE IF NOT EXISTS analytics_workspaces (
      id VARCHAR(36) PRIMARY KEY,
      owner_id VARCHAR(36) NOT NULL,
      name VARCHAR(100) NOT NULL,
      saved_at DATETIME(3) NOT NULL,
      snapshot JSON NOT NULL,
      INDEX analytics_owner_saved (owner_id, saved_at, id),
      CONSTRAINT analytics_workspace_owner FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  }

  async down(db: QueryRunner) {
    await db.query('DROP TABLE analytics_workspaces');
  }
}
