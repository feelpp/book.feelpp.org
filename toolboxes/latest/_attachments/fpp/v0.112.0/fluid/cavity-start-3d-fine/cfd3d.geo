SetFactory("OpenCASCADE");
Box(1) = {0, 0, 0, 1, 1, 1};

Transfinite Curve "*" = 13 Using Bump 0.06;
Transfinite Surface "*";
Transfinite Volume "*";

// The positive y face moves in the x direction. Its rim remains fixed.
Physical Surface("moving-wall") = {4};
Physical Surface("noslip-wall") = {1, 2, 3, 5, 6};
rim() = Boundary{ Surface{4}; };
Physical Curve("noslip-corner") = {rim()};
Physical Volume("Fluid") = {1};
