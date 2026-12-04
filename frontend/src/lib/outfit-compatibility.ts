import type { OutfitCompatibilityResponse } from '@/lib/api';

export interface CompatibilityDisplayDecision {
  isStructurallyInvalid: boolean;
  finalLabel: string;
  finalIsCompatible: boolean;
  structuralIssues: string[];
  structuralWarnings: string[];
  showMlAsFinalResult: boolean;
  showNumericalScore: boolean;
  showProgressBar: boolean;
  showCompatibleBadge: boolean;
  displayScoreText: string | null;
  rawModelClass: number;
  rawModelProbability: number;
}

export function deriveCompatibilityDisplay(
  result: OutfitCompatibilityResponse,
): CompatibilityDisplayDecision {
  const structural = result.structural_validation;
  const finalAssessment = result.final_assessment;
  const modelPrediction = result.model_prediction;

  const isStructurallyInvalid =
    structural?.is_valid === false ||
    finalAssessment?.status === 'invalid_structure' ||
    finalAssessment?.gated_by_structure === true;

  const rawModelClass = modelPrediction?.compatibility_class ?? result.compatibility_class;
  const rawScore = modelPrediction?.raw_compatibility_probability ?? result.score;
  const rawModelProbability = Number.isFinite(rawScore) ? Math.min(1, Math.max(0, rawScore)) : 0;

  if (isStructurallyInvalid) {
    const structuralIssues =
      structural?.issues && structural.issues.length > 0
        ? structural.issues
        : [finalAssessment?.summary || 'This combination does not form a valid outfit structure.'];

    return {
      isStructurallyInvalid: true,
      finalLabel: 'Invalid Outfit Structure',
      finalIsCompatible: false,
      structuralIssues,
      structuralWarnings: structural?.warnings ?? [],
      showMlAsFinalResult: false,
      showNumericalScore: false,
      showProgressBar: false,
      showCompatibleBadge: false,
      displayScoreText: null,
      rawModelClass,
      rawModelProbability,
    };
  }

  const finalIsCompatible =
    finalAssessment !== undefined && finalAssessment !== null
      ? finalAssessment.is_compatible
      : rawModelClass === 1;

  return {
    isStructurallyInvalid: false,
    finalLabel: finalIsCompatible ? 'Compatible' : 'Not compatible',
    finalIsCompatible,
    structuralIssues: [],
    structuralWarnings: structural?.warnings ?? [],
    showMlAsFinalResult: true,
    showNumericalScore: true,
    showProgressBar: true,
    showCompatibleBadge: finalIsCompatible,
    displayScoreText: rawModelProbability.toFixed(2),
    rawModelClass,
    rawModelProbability,
  };
}

export interface FriendlyVerdict {
  complete: boolean;
  scoreOutOf10: number | null;
  title: string;
  tone: 'great' | 'good' | 'okay' | 'poor';
  reasons: string[];
  fixes: string[];
}

/** Plain-language version of the compatibility result for the app. */
export function deriveFriendlyVerdict(result: OutfitCompatibilityResponse): FriendlyVerdict {
  const display = deriveCompatibilityDisplay(result);
  if (display.isStructurallyInvalid) {
    return {
      complete: false,
      scoreOutOf10: null,
      title: 'Not a complete outfit yet',
      tone: 'poor',
      reasons: [],
      fixes: display.structuralIssues,
    };
  }
  const style = display.rawModelProbability;
  const harmony = result.color_analysis?.mean_compatibility_score ?? null;
  const blended = harmony === null ? style : 0.65 * style + 0.35 * (harmony / 100);
  const score = Math.round(blended * 100) / 10;
  const tone: FriendlyVerdict['tone'] =
    score >= 7.5 ? 'great' : score >= 5.5 ? 'good' : score >= 4 ? 'okay' : 'poor';
  const title = {
    great: 'Great match',
    good: 'These work well together',
    okay: 'Could work',
    poor: "These don't quite go together",
  }[tone];
  const reasons: string[] = [];
  reasons.push(
    style >= 0.7
      ? 'Pieces like these are often worn together.'
      : style >= 0.5
        ? 'A slightly unusual pairing, but it can work.'
        : 'This kind of pairing is rarely worn together.',
  );
  if (harmony !== null) {
    reasons.push(
      harmony >= 70
        ? 'The colours go well together.'
        : harmony >= 50
          ? 'The colours are okay together.'
          : 'The colours clash a little.',
    );
  }
  const fixes: string[] = [];
  if (harmony !== null && harmony < 50) {
    fixes.push('Try swapping one piece for a neutral (black, white, beige, grey or denim).');
  }
  if (style < 0.5) {
    fixes.push('Open Suggestions to see combinations that are worn together more often.');
  }
  const missing = (result.structural_validation?.warnings ?? []).filter((w) =>
    /no (bottom|top)/i.test(w),
  );
  fixes.push(...missing);
  return { complete: true, scoreOutOf10: score, title, tone, reasons, fixes };
}
