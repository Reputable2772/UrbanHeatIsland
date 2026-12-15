{
  description = "UrbanHeat - AI-Powered Urban Heat Island Analysis devShell";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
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
          startBackend = pkgs.writeShellScriptBin "start-backend" ''
            exec uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000 "$@"
          '';
          startFrontend = pkgs.writeShellScriptBin "start-frontend" ''
            exec npm --prefix frontend run dev -- "$@"
          '';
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
            python-pptx
          ]);
        in
        {
          default = pkgs.mkShell {
            packages = [
              pythonEnv
              pkgs.nodejs_22
              pkgs.sqlite
              pkgs.curl
              startBackend
              startFrontend
            ];

            shellHook = ''
              export PYTHONPATH="$PWD/backend''${PYTHONPATH:+:$PYTHONPATH}"
              alias start-backend="uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000"
              alias start-frontend="npm --prefix frontend run dev"
            '';
          };
        });
    };
}
