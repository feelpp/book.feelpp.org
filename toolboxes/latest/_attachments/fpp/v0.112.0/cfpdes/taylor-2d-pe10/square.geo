SetFactory("OpenCASCADE");
Rectangle(1) = {-1, -1, 0, 2, 2};
Characteristic Length{ PointsOf{ Surface{1}; } } = 0.04;
Physical Curve("Gamma_D") = {1};
Physical Curve("Gamma_N") = {2,3,4};
Physical Surface("Omega") = {1};
