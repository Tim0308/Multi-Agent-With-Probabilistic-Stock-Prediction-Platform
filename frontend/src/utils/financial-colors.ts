/**
 * Professional financial color palette inspired by Bloomberg/Reuters
 * Designed for accessibility and color-blind friendliness
 */

export const financialColors = {
    // Primary action colors
    profit: {
        light: 'hsl(142, 71%, 45%)',  // Green
        DEFAULT: 'hsl(142, 76%, 36%)', // Darker green
        dark: 'hsl(142, 71%, 45%)',    // Lighter for dark mode
    },
    loss: {
        light: 'hsl(0, 84%, 60%)',     // Red
        DEFAULT: 'hsl(0, 72%, 51%)',   // Darker red  
        dark: 'hsl(0, 84%, 60%)',      // Lighter for dark mode
    },
    target: {
        light: 'hsl(280, 70%, 55%)',   // Purple
        DEFAULT: 'hsl(280, 70%, 50%)', // Medium purple
        dark: 'hsl(280, 70%, 60%)',    // Lighter for dark mode
    },

    // Chart accent colors (color-blind safe)
    chart: {
        blue: 'hsl(210, 100%, 56%)',      // Primary blue
        orange: 'hsl(25, 95%, 53%)',      // Secondary orange
        teal: 'hsl(173, 80%, 40%)',       // Tertiary teal
        amber: 'hsl(43, 96%, 56%)',       // Quaternary amber
        indigo: 'hsl(243, 75%, 59%)',     // Accent indigo
    },

    // Confidence bands
    confidence: {
        high: 'hsla(210, 100%, 56%, 0.1)',   // Light blue
        medium: 'hsla(210, 100%, 56%, 0.15)', // Medium blue
        low: 'hsla(210, 100%, 56%, 0.2)',     // Darker blue
    },

    // Neutral/UI colors
    neutral: {
        50: 'hsl(210, 40%, 98%)',
        100: 'hsl(210, 40%, 96%)',
        200: 'hsl(214, 32%, 91%)',
        300: 'hsl(213, 27%, 84%)',
        400: 'hsl(215, 20%, 65%)',
        500: 'hsl(215, 16%, 47%)',
        600: 'hsl(215, 19%, 35%)',
        700: 'hsl(215, 25%, 27%)',
        800: 'hsl(217, 33%, 17%)',
        900: 'hsl(222, 47%, 11%)',
    },
};

/**
 * Get color based on numeric value (profit/loss)
 */
export function getValueColor(value: number, isDark = false): string {
    if (value > 0) {
        return isDark ? financialColors.profit.dark : financialColors.profit.DEFAULT;
    } else if (value < 0) {
        return isDark ? financialColors.loss.dark : financialColors.loss.DEFAULT;
    }
    return isDark ? financialColors.neutral[400] : financialColors.neutral[600];
}

/**
 * Get Tailwind class for value-based coloring
 */
export function getValueColorClass(value: number): string {
    if (value > 0) return 'text-profit';
    if (value < 0) return 'text-loss';
    return 'text-muted-foreground';
}
