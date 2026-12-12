import { MigrationInterface, QueryRunner } from 'typeorm';

export class InitialWorkspace1765584000000 implements MigrationInterface {
  async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(`CREATE TABLE IF NOT EXISTS users (
      id VARCHAR(36) PRIMARY KEY,
      email VARCHAR(254) NOT NULL UNIQUE,
      name VARCHAR(100) NOT NULL,
      password_hash VARCHAR(200) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
    await queryRunner.query(`CREATE TABLE IF NOT EXISTS invoices (
      id VARCHAR(36) PRIMARY KEY,
      owner_id VARCHAR(36) NOT NULL,
      number VARCHAR(50) NOT NULL,
      supplier VARCHAR(200) NOT NULL,
      issued_on DATE NOT NULL,
      amount_minor INT UNSIGNED NOT NULL,
      currency CHAR(3) NOT NULL,
      INDEX invoice_owner_date (owner_id, issued_on),
      CONSTRAINT invoice_owner FOREIGN KEY (owner_id) REFERENCES users(id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  }

  async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query('DROP TABLE invoices');
    await queryRunner.query('DROP TABLE users');
  }
}
