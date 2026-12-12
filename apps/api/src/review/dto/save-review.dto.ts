import { Type } from 'class-transformer';
import {
  ArrayMaxSize, ArrayUnique, IsArray, IsBoolean, IsIn, IsInt, IsString, IsUUID, Length, MaxLength, Min,
  ValidateIf, ValidateNested,
} from 'class-validator';
import type { CustomFieldDefinition } from '../models/invoice-review';

class ReviewValueDto {
  @IsString()
  @MaxLength(1000)
  value!: string;

  @ValidateIf((_object, value) => value !== undefined && value !== null)
  @IsInt()
  @Min(0)
  sourcePage?: number | null;
}

class FieldEditDto extends ReviewValueDto {
  @IsString()
  @Length(1, 128)
  fieldId!: string;
}

class NewColumnValueDto extends ReviewValueDto {
  @IsUUID('4')
  definitionId!: string;
}

class CustomFieldDto implements CustomFieldDefinition {
  @IsUUID('4')
  id!: string;

  @IsString()
  @Length(1, 100)
  printedLabel!: string;

  @IsIn(['document', 'line_item'])
  scope!: CustomFieldDefinition['scope'];

  @ValidateIf((_object, value) => value !== undefined)
  @IsString()
  @MaxLength(80)
  section?: string;
}

class NewReviewRowDto {
  @IsString()
  @MaxLength(1000)
  description!: string;

  @IsString()
  @MaxLength(1000)
  quantity!: string;

  @IsString()
  @MaxLength(1000)
  unitPrice!: string;

  @IsString()
  @MaxLength(1000)
  amount!: string;

  @ValidateIf((_object, value) => value !== undefined && value !== null)
  @IsInt()
  @Min(0)
  sourcePage?: number | null;

  @ValidateIf((_object, value) => value !== undefined)
  @IsArray()
  @ArrayMaxSize(40)
  @ArrayUnique((cell: NewColumnValueDto | null) => cell?.definitionId)
  @ValidateNested({ each: true })
  @Type(() => NewColumnValueDto)
  columns?: NewColumnValueDto[];
}

export class ReviewRevisionDto {
  @IsInt()
  @Min(0)
  revision!: number;
}

class ReviewWithWarningsDto extends ReviewRevisionDto {
  @ValidateIf((_object, value) => value !== undefined)
  @IsBoolean()
  acknowledgeAnalysisWarnings?: boolean;
}

export class VerifyReviewDto extends ReviewWithWarningsDto {
  @ValidateIf((_object, value) => value !== undefined)
  @IsBoolean()
  allowUnresolvedCurrency?: boolean;
}

export class SaveReviewDto extends ReviewWithWarningsDto {
  @IsArray()
  @ArrayMaxSize(250)
  @ArrayUnique((edit: FieldEditDto | null) => edit?.fieldId)
  @ValidateNested({ each: true })
  @Type(() => FieldEditDto)
  edits!: FieldEditDto[];

  @IsArray()
  @ArrayMaxSize(25)
  @ValidateNested({ each: true })
  @Type(() => NewReviewRowDto)
  newRows!: NewReviewRowDto[];

  @ValidateIf((_object, value) => value !== undefined)
  @IsArray()
  @ArrayMaxSize(40)
  @ArrayUnique((field: CustomFieldDto | null) => field?.id)
  @ValidateNested({ each: true })
  @Type(() => CustomFieldDto)
  customFields?: CustomFieldDto[];
}
