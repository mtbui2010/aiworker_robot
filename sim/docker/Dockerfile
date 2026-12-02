# aiworker:<ROS_DISTRO> - the ONE image of the robot's container family (docs/containers.md): the public ROS 2 image of that release plus the
# system libraries the robot software AND the simulators need, and nothing else. No MuJoCo, trimesh, coacd, torch or Isaac here: those live in
# venvs under /venv (aiworker_venv, mujoco_venv, issac_venv), made by `make install [SIM=mujoco|issac]`, so a container used for the real
# robot never has them.
# Build: make install (mk/container.mk builds it when absent). One release = sim/docker/ros/<ROS_DISTRO>.env + common.apt/<ROS_DISTRO>.apt.
# Pattern taken from kcare_robot/sim/docker/Dockerfile (own names).
ARG ROS_DISTRO=humble
FROM ros:${ROS_DISTRO}-ros-base
ARG ROS_DISTRO
# the user that already owns uid 1000 in the public image (Ubuntu 24.04 has `ubuntu`; 22.04 has none): renamed to admin below
ARG UID1000_USER=

# retry-friendly: a flaky mirror is retried, and no question is asked
ENV DEBIAN_FRONTEND=noninteractive
RUN printf 'Acquire::Retries "5";\nAcquire::http::Timeout "30";\n' > /etc/apt/apt.conf.d/80-retries

# The packages: sim/docker/ros/common.apt (+ <ROS_DISTRO>.apt), @ROS_DISTRO@ replaced; the reasons are listed in common.apt.
COPY ros/common.apt ros/${ROS_DISTRO}.apt /tmp/ros-apt/
RUN apt-get update \
    && sed "s/@ROS_DISTRO@/${ROS_DISTRO}/g" /tmp/ros-apt/common.apt /tmp/ros-apt/${ROS_DISTRO}.apt | grep -v '^#' \
       | xargs -r apt-get install -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* /tmp/ros-apt

# the user the container and the compose file run as: admin, uid/gid 1000, home, passwordless sudo.
# UID1000_USER set: that user (and its group) is renamed, home moved; else admin is created.
ARG USERNAME=admin
ARG USER_UID=1000
ARG USER_GID=1000
RUN if [ -n "$UID1000_USER" ]; then \
        usermod --login "$USERNAME" --home "/home/$USERNAME" --move-home "$UID1000_USER" \
        && groupmod --new-name "$USERNAME" "$(getent group "$USER_GID" | cut -d: -f1)"; \
    else \
        groupadd --gid "$USER_GID" "$USERNAME" \
        && useradd --uid "$USER_UID" --gid "$USER_GID" --create-home --shell /bin/bash "$USERNAME"; \
    fi \
    && echo "$USERNAME ALL=(ALL) NOPASSWD:ALL" > "/etc/sudoers.d/$USERNAME" \
    && chmod 0440 "/etc/sudoers.d/$USERNAME"

# Every shell in the container gets ROS 2 and, when it exists, the workspace of the sim ($SIM_ROOT/ws_sim, default /sim).
RUN for h in /root /home/admin; do touch $h/.bashrc; sed -i '/\.entrypoint\.sh/d' $h/.bashrc && printf '%s\n' \
        "source /opt/ros/${ROS_DISTRO}/setup.bash" \
        '[ -f "${SIM_ROOT:-/sim}/ws_sim/install/setup.bash" ] && source "${SIM_ROOT:-/sim}/ws_sim/install/setup.bash"' >> $h/.bashrc; done

# the venv root of the container (VENV_ROOT): owned by the user, so make install can create the venvs there
RUN mkdir -p /venv && chown "$USERNAME:$USERNAME" /venv

# MuJoCo renders cameras headless through EGL
ENV MUJOCO_GL=egl
USER $USERNAME
WORKDIR /home/$USERNAME
