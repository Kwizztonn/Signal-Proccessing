function matlab_reference(in_file, out_file)
% The basic calculations of TRDSP with the functions of the MATLAB Signal Processing Toolbox.
% Runs unchanged in MATLAB and in GNU Octave (packages signal and control); called by matlab_comparison.py.
% Units: x in g, fs and frequencies in Hz, speed in rev/min, velocity in mm/s.
  octave = exist('OCTAVE_VERSION', 'builtin') > 0;
  if octave
    pkg('load', 'signal');
  end
  in = load(in_file);
  x = in.x(:); fs = in.fs; nfft = in.nfft; hop = in.hop; band = in.band(:)' / (fs / 2);
  w = 0.5 - 0.5 * cos(2 * pi * (0:nfft-1)' / nfft);  % hann(nfft, 'periodic')

  if octave
    % Octave takes the overlap as a fraction and removes the mean unless told not to.
    [psd, f] = pwelch(x, w, 1 - hop / nfft, nfft, fs, 'onesided', 'none');
    [s, ~, ~] = specgram(x, nfft, fs, w, nfft - hop);
  else
    [psd, f] = pwelch(x, w, nfft - hop, nfft, fs);
    [s, ~, ~] = spectrogram(x, w, nfft - hop, nfft, fs);
  end
  out.f = f; out.psd = psd;
  out.power = psd * fs * sum(w .^ 2) / sum(w) ^ 2;
  out.frames = abs(s(:, in.frames)) * 2 / sum(w);
  out.frame_count = size(s, 2);
  out.stats = [sqrt(mean(x .^ 2)), max(abs(x)), max(x) - min(x)];

  out.low = zero_phase(x, 4, band(2), 'low');
  out.high = zero_phase(x, 4, band(1), 'high');
  out.band = zero_phase(x, 4, band, 'bandpass');
  out.stop = zero_phase(x, 4, band, 'stop');

  % Envelope spectrum, of the whole signal and of the band
  [out.envelope, out.envelope_spectrum] = envelope_lines(x - mean(x));
  [out.band_envelope, out.band_envelope_spectrum] = envelope_lines(zero_phase(in.faded(:) - mean(in.faded), 4, band, 'bandpass'));

  % Velocity: divide every line by 2 pi i f, then 10 Hz high-pass
  n = numel(x);
  k = [0:ceil(n / 2) - 1, -floor(n / 2):-1]' * fs / n;
  X = fft(x); X(1) = 0; k(1) = 1;
  out.velocity = zero_phase(real(ifft(X ./ (2i * pi * k))) * 9806.65, 4, 10 / (fs / 2), 'high');

  % Order band at constant speed: move the order to 0 Hz, low-pass, move back
  turn = exp(2i * pi * in.order * in.rpm(1) / 60 * (0:n-1)' / fs);
  z = hilbert(x) .* conj(turn);
  cut = in.half_width * in.rpm(1) / 60 / (fs / 2);
  out.order_band = real(complex(zero_phase(real(z), 4, cut, 'low'), zero_phase(imag(z), 4, cut, 'low')) .* turn);

  % Order spectrum: four times finer in time, spline onto equal shaft angles, one Hann window over the record
  sp = in.speed(:);
  turns = [0; cumsum((sp(1:n-1) + sp(2:n)) / 2)] / 60 / fs;
  fine = resample(x, 4, 1); fine = fine(1:4*(n-1)+1);
  m = in.points;
  t = interp1(turns, (0:n-1)', min((0:m-1)' / in.per_rev, turns(end)), 'spline');
  a = interp1((0:numel(fine)-1)' / 4, fine, t, 'spline');
  v = 0.5 - 0.5 * cos(2 * pi * (0:m-1)' / m);
  A = abs(fft(a .* v)) * 2 / sum(v);
  out.order_spectrum = A(1:floor(m / 2) + 1);

  % Complex Morlet transform as a plain convolution: pi^-1/2 B^-1/2 exp(2 pi i C t - t^2 / B), a sine of 1 reads 1
  out.cwt = zeros(numel(in.rows), numel(x));
  for r = 1:numel(in.rows)
    f0 = in.rows(r); L = ceil(6 * sqrt(in.B) * in.C / f0 * fs); u = (-L:L)' / fs * f0 / in.C;
    psi = 2 / sqrt(pi * in.B) * exp(2i * pi * in.C * u - u .^ 2 / in.B) * f0 / in.C / fs;
    c = fftfilt(psi, [x - mean(x); zeros(2 * L, 1)]);
    out.cwt(r, :) = abs(c(L + 1:L + n)).';
  end
  out.half = resample(x, 1, 2);
  if octave
    out.program = ['GNU Octave ', version()];
  else
    out.program = ['MATLAB ', version()];
  end
  save(out_file, '-struct', 'out', '-v7');
end

function [e, lines] = envelope_lines(y)
  e = abs(hilbert(y));
  E = abs(fft(e - mean(e))) / numel(e);
  lines = 2 * E(2:floor(numel(e) / 2));
end

function y = zero_phase(x, order, wn, type)
% filtfilt section by section: the polynomials of a narrow filter of order 4 or 8 lose digits, the sections do not.
  if numel(wn) == 2 && strcmp(type, 'bandpass')
    [z, p, k] = butter(order, wn);
  else
    [z, p, k] = butter(order, wn, type);
  end
  [sos, g] = zp2sos(z, p, k);
  y = x * g ^ 2;
  for i = 1:size(sos, 1)
    y = filtfilt(sos(i, 1:3), sos(i, 4:6), y);
  end
end
