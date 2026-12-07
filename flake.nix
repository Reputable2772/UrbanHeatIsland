{
  description = "UrbanHeat - AI-Powered Urban Heat Island Analysis devShell";

  inputs = {
    nixpkgs.url = "nixpkgs";
  };

  outputs = { self, nixpkgs }:
    let
      supportedSystems = [ "x86_64-linux" "aarch64-linux" ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
    in
    {
      devShells = forAllSystems (system:
        let
          pkgs = import nixpkgs { inherit system; };
          pythonEnv = pkgs.python313.withPackages (ps: with ps; [
            fastapi
            uvicorn
            watchfiles
            sqlalchemy
            geoalchemy2
            psycopg2
            pydantic
            pydantic-settings
            python-dotenv
            python-multipart
            pandas
            numpy
            geopandas
            shapely
            rasterio
            openai
            reportlab
            matplotlib
            httpx
            pytest
          ]);
        in
        {
          default = pkgs.mkShell {
            packages = [
              pythonEnv
              pkgs.nodejs_22
              pkgs.sqlite
              pkgs.curl
            ];

            shellHook = ''
              export PYTHONPATH="$PWD/backend''${PYTHONPATH:+:$PYTHONPATH}"
            '';
          };
        });
    };
}
