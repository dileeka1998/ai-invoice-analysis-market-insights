import { MigrationInterface, QueryRunner } from 'typeorm';

export class InvoiceReviewRevisions1765584000003 implements MigrationInterface {
  async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`CREATE TABLE IF NOT EXISTS invoice_review_revisions (
      job_id VARCHAR(36) NOT NULL,
      revision INT UNSIGNED NOT NULL,
      actor_id VARCHAR(36) NOT NULL,
      created_at DATETIME(3) NOT NULL,
      snapshot JSON NOT NULL,
      changes JSON NOT NULL,
      PRIMARY KEY (job_id, revision),
      CONSTRAINT review_extracted_invoice FOREIGN KEY (job_id) REFERENCES extracted_invoices(job_id),
      CONSTRAINT review_actor FOREIGN KEY (actor_id) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  }

  async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query('DROP TABLE invoice_review_revisions');
  }
}
