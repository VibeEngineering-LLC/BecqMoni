using System;

namespace BecquerelMonitor
{
    /// <summary>
    /// Пометки импорта из бинарного LSRM .spe: что было в файле.
    /// Не сохраняются в файл спектра; нужны экспорту, чтобы вернуть содержимое файла, а не пересчёт и не значения по умолчанию.
    /// </summary>
    public class LsrmImportMarks
    {
        /// <summary>
        /// Коэффициенты FWHM из LSRM .spe (кэВ, полином от √E); null — в файле их не было.
        /// </summary>
        public double[] FwhmCoefficients { get; set; }

        /// <summary>
        /// Кривая ширины, которую импорт положил в документ; null — в модель ширины приложения не легла.
        /// </summary>
        public FwhmCalibration FwhmApplied { get; set; }

        /// <summary>
        /// В файле была масса пробы (SAMPLEMASS).
        /// </summary>
        public bool HadMass { get; set; }

        /// <summary>
        /// В файле был объём пробы (SAMPLEVOLUME).
        /// </summary>
        public bool HadVolume { get; set; }

        /// <summary>
        /// Масса пробы документа (кг) сразу после импорта.
        /// </summary>
        public double WeightAtImport { get; set; }

        /// <summary>
        /// Объём пробы документа (л) сразу после импорта.
        /// </summary>
        public double VolumeAtImport { get; set; }
    }
}
