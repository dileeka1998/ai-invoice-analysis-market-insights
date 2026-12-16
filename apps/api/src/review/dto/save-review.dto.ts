import { Type } from 'class-transformer';
import {
  ArrayMaxSize, ArrayMinSize, ArrayUnique, IsArray, IsBoolean, IsIn, IsInt, IsNumber, IsObject, IsString, IsUUID, Length, Max, MaxLength, Min,
  ValidateIf, ValidateNested,
} from 'class-validator';
import { standardRowValues } from '../models/invoice-review';
import type { CustomFieldDefinition, SourceMark } from '../models/invoice-review';

class SourceMarkDto implements SourceMark {
  @IsInt()
  @Min(0)
  pageIndex!: number;

  @IsArray()
  @ArrayMinSize(4)
  @ArrayMaxSize(4)
  @IsNumber({}, { each: true })
  @Min(0, { each: true })
  @Max(1, { each: true })
  bbox!: SourceMark['bbox'];

  @ValidateIf((_object, value) => value !== undefined)
  @IsArray()
  @ArrayMinSize(1)
  @ArrayMaxSize(150)
  regions?: SourceMark['regions'];
}

class StandardRowMarkDto extends SourceMarkDto {
  @IsIn(standardRowValues)
  column!: (typeof standardRowValues)[number];
}

class ReviewValueDto {
  @IsString()
  @MaxLength(1000)
  value!: string;

  @ValidateIf((_object, value) => value !== undefined && value !== null)
  @IsInt()
  @Min(0)
  sourcePage?: number | null;

  @ValidateIf((_object, value) => value !== undefined && value !== null)
  @IsObject()
  @ValidateNested()
  @Type(() => SourceMarkDto)
  manualSource?: SourceMarkDto | null;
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

  @ValidateIf((_object, value) => value !== undefined)
  @IsArray()
  @ArrayMaxSize(4)
  @ArrayUnique((mark: StandardRowMarkDto | null) => mark?.column)
  @ValidateNested({ each: true })
  @Type(() => StandardRowMarkDto)
  sourceMarks?: StandardRowMarkDto[];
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
