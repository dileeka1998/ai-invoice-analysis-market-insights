import { MigrationInterface, QueryRunner } from 'typeorm';

export class ProductMappings1765584000007 implements MigrationInterface {
  async up(db: QueryRunner) {
    await db.query(`CREATE TABLE IF NOT EXISTS product_mappings (
      job_id VARCHAR(36) NOT NULL,
      revision INT UNSIGNED NOT NULL,
      row_id INT UNSIGNED NOT NULL,
      reviewer_id VARCHAR(36) NOT NULL,
      confirmed_at DATETIME(3) NOT NULL,
      confirmation JSON NOT NULL,
      PRIMARY KEY (job_id, revision, row_id),
      FOREIGN KEY (job_id, revision) REFERENCES invoice_review_revisions(job_id, revision) ON DELETE CASCADE,
      FOREIGN KEY (reviewer_id) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  }

  async down(db: QueryRunner) {
    await db.query('DROP TABLE product_mappings');
  }
}
