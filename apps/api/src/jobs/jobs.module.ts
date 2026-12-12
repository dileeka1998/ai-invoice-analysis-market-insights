import { DynamicModule, Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { JobsController } from './controllers/jobs.controller';
import { uploadJobEntity } from './entities/upload-job.entity';
import { JobsRepository } from './repositories/jobs.repository';
import { MemoryJobsRepository } from './repositories/memory-jobs.repository';
import { MySqlJobsRepository } from './repositories/mysql-jobs.repository';
import { JobBriefService } from './services/job-brief.service';
import { JobsService } from './services/jobs.service';

@Module({})
export class JobsModule {
  static register(useMysql: boolean, authModule: DynamicModule): DynamicModule {
    return {
      module: JobsModule,
      imports: useMysql ? [authModule, TypeOrmModule.forFeature([uploadJobEntity])] : [authModule],
      controllers: [JobsController],
      providers: [JobsService, JobBriefService, {
        provide: JobsRepository, useClass: useMysql ? MySqlJobsRepository : MemoryJobsRepository,
      }],
    };
  }
}
