import { MigrationInterface, QueryRunner } from 'typeorm';

export class ExtractedInvoices1765584000002 implements MigrationInterface {
  async up(queryRunner: QueryRunner): Promise<void> {
    const table = await queryRunner.getTable('upload_jobs');
    if (!table?.indices.some(index => index.name === 'upload_job_queue')) {
      await queryRunner.query('CREATE INDEX upload_job_queue ON upload_jobs (status, created_at, id)');
    }
    await queryRunner.query(`CREATE TABLE IF NOT EXISTS extraction_predictions (
      job_id VARCHAR(36) PRIMARY KEY,
      result JSON NOT NULL,
      CONSTRAINT extraction_prediction_job FOREIGN KEY (job_id) REFERENCES upload_jobs(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
    await queryRunner.query(`CREATE TABLE IF NOT EXISTS extracted_invoices (
      job_id VARCHAR(36) PRIMARY KEY,
      record JSON NOT NULL,
      CONSTRAINT extracted_invoice_job FOREIGN KEY (job_id) REFERENCES upload_jobs(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  }

  async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query('DROP TABLE extracted_invoices');
    await queryRunner.query('DROP TABLE extraction_predictions');
    await queryRunner.query('DROP INDEX upload_job_queue ON upload_jobs');
  }
}
